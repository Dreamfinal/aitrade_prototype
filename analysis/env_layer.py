"""env_layer.py — Layer B: market environment veto/modifier (MT5 pivot spec §2).

Wraps the existing pipeline: it NEVER touches the signal classifier (ta_advisor.classify)
or the level maths — it only inspects a `trade` verdict that ta_advisor already produced and
either lets it through, shrinks the size, or downgrades it to 'รอ' (wait). Six guards run
fail-fast in spec order 1→6; the first hard veto wins, size modifiers compound along the way.

Pure compute (INV-3 spirit): no network, no MT5 import, no clock except the `now` you pass.
Network (ForexFactory calendar) lives in news_calendar.py and is handed in as `news_events`,
so this module — and its tests — never hit the wire.

⚠️ EVERY threshold below is a *reasoned starting point, not a tuned truth* (spec §4 "กฎกันพลาด#1").
They MUST survive walk-forward / OOS before anyone trusts them — do not harden into law.
"""
import time
from dataclasses import dataclass, field
from datetime import datetime, time as dtime, timezone

from analysis import indicators

# ── thresholds (starting points — walk-forward/OOS BEFORE believing, spec §4) ──
MA_LEN = 200                 # regime filter: trend backbone
VOLATILE_ATR_PCT = 0.015     # ATR/price > 1.5% = "volatile" regime (informational)
NEWS_BLACKOUT_MIN = 15       # no entry within ±15 min of a high-impact event
NEWS_REDUCE_LO, NEWS_REDUCE_HI = 15, 60   # 60..15 min BEFORE = half size (approach risk)
CORR_MAX = 0.7               # rolling-20 |corr| above this = duplicated exposure
ATR_VOL_MULT = 2.0           # current ATR > 2× its median = high vol -> halve risk (vol targeting)
RR_MIN = 2.0                 # cost-aware net RR floor (mirrors ta_advisor.RR_MIN)
HALF = 0.5
OVERLAP_START_H, OVERLAP_END_H = 13, 17   # London–NY overlap, UTC hours (full size window)
GOLD_ROLL_START, GOLD_ROLL_END = dtime(21, 55), dtime(23, 5)   # gold rollover blackout (UTC)

VERDICT_TRADE = "trade"
VERDICT_WAIT = "รอ"          # mirrors ta_advisor.VERDICT_WAIT
VERDICT_HALF = "ครึ่งไซส์"   # trade, but at a reduced size_mult


@dataclass
class EnvDecision:
    """verdict_mod: 'trade' (full) | 'ครึ่งไซส์' (trade, size_mult<1) | 'รอ' (vetoed).
    size_mult: session×news×corr×atr product (0 when vetoed). reasons: human-readable trail."""
    verdict_mod: str
    size_mult: float
    reasons: list = field(default_factory=list)


# ── individual guards: each returns None (inert/pass) | ("veto", why) | ("reduce", mult, why) ──

def _regime(df):
    """Guard 1 — long-only system: a buy setup that sits BELOW the MA200 backbone is countertrend
    -> wait. Needs ≥MA_LEN bars to judge; too-short history stays inert (can't see => don't veto)."""
    close = df["close"]
    if len(close) < MA_LEN:
        return None
    ma200 = close.rolling(MA_LEN).mean().iloc[-1]
    price = close.iloc[-1]
    if price < ma200:
        return ("veto", f"regime: price {price:.2f} < MA200 {ma200:.2f} (สวนเทรนด์ใหญ่)")
    return None


def _news(now, events):
    """Guard 2 — high-impact news (NFP/CPI/FOMC): ±15 min = blackout (veto); 60..15 min before =
    half size. `events` = [{ts, impact, title}]; only 'High' impact counts. Empty -> inert."""
    if not events:
        return None
    for ev in events:
        if str(ev.get("impact", "")).lower() != "high":
            continue
        mins_until = (ev["ts"] - now) / 60.0          # +future, -past
        if abs(mins_until) <= NEWS_BLACKOUT_MIN:
            return ("veto", f"news blackout ±15น. ({ev.get('title', 'high-impact')})")
        if NEWS_REDUCE_LO < mins_until <= NEWS_REDUCE_HI:
            return ("reduce", HALF, f"news ใกล้ ({int(mins_until)}น.) ลดไซส์")
    return None


def _session(now, symbol_info, spread_median, is_gold):
    """Guard 3 — session/spread: gold rollover 21:55–23:05 UTC = veto (illiquid); live spread >
    2× its median = veto (blown out); outside London–NY overlap 13–17 UTC = half size."""
    dt = datetime.utcfromtimestamp(now)
    if is_gold and GOLD_ROLL_START <= dt.time() <= GOLD_ROLL_END:
        return ("veto", "gold rollover blackout 21:55–23:05 UTC (สเปรดกว้าง)")
    if symbol_info and spread_median is not None:
        spread = symbol_info.get("spread") or 0
        if spread > spread_median * 2:
            return ("veto", f"spread {spread} > median×2 ({spread_median}) — สภาพคล่องแย่")
    if not (OVERLAP_START_H <= dt.hour < OVERLAP_END_H):
        return ("reduce", HALF, f"นอก London–NY overlap (UTC {dt.hour:02d}:00) ลดไซส์")
    return None


def _correlation(df, held_returns):
    """Guard 4 — rolling-20 return correlation vs each already-held instrument; |corr|>0.7 means
    the new trade is the same bet again -> halve size. `held_returns` = {symbol: pct_change series}."""
    if not held_returns:
        return None
    ret = df["close"].pct_change().tail(20)
    for sym, other in held_returns.items():
        c = ret.corr(other.tail(20))
        if c is not None and c == c and abs(c) > CORR_MAX:   # c==c rejects NaN
            return ("reduce", HALF, f"corr |{c:.2f}|>0.7 กับ {sym} (exposure ก้อนเดียว)")
    return None


def _atr_vol(df):
    """Guard 5 — vol targeting: current ATR14 > 2× its own median = elevated vol -> halve the
    risk budget (1%→0.5%). Reuses the project's Wilder ATR (no reinvented indicator)."""
    if len(df) < indicators.ATR_LEN + 1:
        return None
    atr = indicators._atr(df["high"], df["low"], df["close"])
    cur, med = atr.iloc[-1], atr.median()
    if med and med == med and cur > ATR_VOL_MULT * med:
        return ("reduce", HALF, f"ATR {cur:.2f} > 2×median {med:.2f}: vol สูง risk 1%→0.5%")
    return None


def cost_aware_rr(levels, symbol_info, *, commission_per_lot=0.0, slippage_points=0.0,
                  nights=1, triple_wed=False, lots=1.0):
    """Guard 6 core — net risk:reward AFTER real trading costs (spec §2 cost model).

    Extends ta_advisor's flat FEE_PCT into a full cost struct: spread + commission + slippage +
    **swap** (the cost research warns "กินกำไรทุกคืน"). All money terms via the symbol's tick_value,
    read live from MT5 symbol_info (free). Long-only.

        net_risk   = gross_risk   + trans_cost + swap_cost
        net_reward = gross_reward − trans_cost − swap_cost
        net_RR     = net_reward / net_risk          (< RR_MIN -> guard vetoes)

    Triple-Swap Wednesday: holding over Wed night books 3× swap (T+2 charges Sat+Sun too).
    swap_long < 0 is a real cost (verified: XAUUSDm swap_long ≈ −493.9); a positive swap is a
    credit and lowers cost. RR is lot-invariant (every term scales with lots), so lots is cosmetic.
    Returns (net_rr, breakdown) or (None, breakdown) when risk degenerates.
    """
    entry, sl, target = levels.entry, levels.stop_loss, levels.target
    if sl is None or target is None:
        return None, {}
    cs = symbol_info.get("contract_size") or 1
    tick_value = symbol_info.get("tick_value") or 0.0
    spread_pts = symbol_info.get("spread") or 0.0
    swap_long = symbol_info.get("swap_long") or 0.0

    gross_risk = (entry - sl) * lots * cs
    gross_reward = (target - entry) * lots * cs

    spread_cost = spread_pts * tick_value * lots          # one full bid/ask gap (enter ask, exit bid)
    commission = commission_per_lot * lots * 2            # round turn
    slippage = slippage_points * tick_value * lots * 2    # both legs
    swap_nights = nights * (3 if triple_wed else 1)
    # assume SWAP_MODE_POINTS (swap_long in points × tick_value); verify per-broker live —
    # some brokers report swap as money or %annual (Exness gold verified points-mode in T1).
    swap_signed = swap_long * tick_value * lots * swap_nights   # <0 = cost, >0 = credit
    swap_cost = max(0.0, -swap_signed)

    trans = spread_cost + commission + slippage
    net_risk = gross_risk + trans + swap_cost
    net_reward = gross_reward - trans - swap_cost
    breakdown = {"gross_risk": gross_risk, "gross_reward": gross_reward, "trans_cost": trans,
                 "swap_cost": swap_cost, "swap_nights": swap_nights, "net_risk": net_risk,
                 "net_reward": net_reward}
    if net_risk <= 0:
        return None, breakdown
    breakdown["net_rr"] = round(net_reward / net_risk, 4)
    return breakdown["net_rr"], breakdown


def evaluate(df, levels, *, symbol_info=None, now=None, news_events=None, held_returns=None,
             spread_median=None, commission_per_lot=0.0, slippage_points=0.0, nights=1,
             triple_wed=None, is_gold=False):
    """Run the 6 guards fail-fast over a `trade` setup. Returns an EnvDecision. The first hard
    veto short-circuits to 'รอ'; otherwise size modifiers compound and the verdict is 'trade'
    (full) or 'ครึ่งไซส์' (reduced). Call ONLY when levels.verdict is already 'trade'."""
    now = time.time() if now is None else now
    reasons, size = [], 1.0

    for guard in (_regime(df),
                  _news(now, news_events),
                  _session(now, symbol_info, spread_median, is_gold),
                  _correlation(df, held_returns),
                  _atr_vol(df)):
        if guard is None:
            continue
        if guard[0] == "veto":
            return EnvDecision(VERDICT_WAIT, 0.0, reasons + [guard[1]])
        size *= guard[1]                                  # ("reduce", mult, why)
        reasons.append(guard[2])

    # Guard 6 — cost-aware RR (needs live symbol_info; inert without it, e.g. crypto path)
    if symbol_info:
        tw = datetime.utcfromtimestamp(now).weekday() == 2 if triple_wed is None else triple_wed
        net_rr, _ = cost_aware_rr(levels, symbol_info, commission_per_lot=commission_per_lot,
                                  slippage_points=slippage_points, nights=nights, triple_wed=tw)
        if net_rr is not None and net_rr < RR_MIN:
            return EnvDecision(VERDICT_WAIT, 0.0, reasons + [f"net RR {net_rr} < {RR_MIN} (รวม swap/cost)"])
        if net_rr is not None:
            reasons.append(f"net RR {net_rr} ≥ {RR_MIN} (หลังหักต้นทุน)")

    verdict_mod = VERDICT_HALF if size < 1.0 else VERDICT_TRADE
    return EnvDecision(verdict_mod, size, reasons or ["ผ่านทุก guard"])


def demo():
    """ponytail self-check — each guard fires on its own clean case (pandas needed)."""
    import pandas as pd
    from analysis.ta_advisor import Levels

    def _df(closes, highs=None, lows=None):
        n = len(closes)
        idx = pd.date_range("2024-01-01", periods=n, freq="h")
        return pd.DataFrame({"open": closes, "high": highs or closes,
                             "low": lows or closes, "close": closes, "volume": [1.0] * n}, index=idx)

    # Mid-overlap clock (UTC 15:00) so the session guard is neutral unless tested.
    overlap_now = datetime(2024, 1, 1, 15, 0, tzinfo=timezone.utc).timestamp()
    lv = Levels(entry=2000.0, stop_loss=1960.0, target=2080.0, rr=2.0, verdict="trade")
    lv_fat = Levels(entry=2000.0, stop_loss=1960.0, target=2120.0, rr=3.0, verdict="trade")  # RR headroom

    # Guard 1: price below MA200 -> veto
    down = list(range(2050, 2050 - 250, -1))             # falling, last < MA200
    d = evaluate(_df(down), lv, now=overlap_now)
    assert d.verdict_mod == VERDICT_WAIT, d

    # Healthy uptrend, no symbol_info -> full trade
    up = [float(x) for x in range(1800, 1800 + 260)]     # rising, last > MA200
    d = evaluate(_df(up), lv, now=overlap_now)
    assert d.verdict_mod == VERDICT_TRADE and d.size_mult == 1.0, d

    # Guard 2: news blackout ±15 -> veto
    ev = [{"ts": overlap_now + 300, "impact": "High", "title": "NFP"}]
    assert evaluate(_df(up), lv, now=overlap_now, news_events=ev).verdict_mod == VERDICT_WAIT
    # approach window (30 min out) -> half
    ev2 = [{"ts": overlap_now + 1800, "impact": "High", "title": "CPI"}]
    d = evaluate(_df(up), lv, now=overlap_now, news_events=ev2)
    assert d.verdict_mod == VERDICT_HALF and d.size_mult == HALF, d

    # Guard 3: outside overlap -> half; gold rollover -> veto
    off_now = datetime(2024, 1, 1, 3, 0, tzinfo=timezone.utc).timestamp()     # 03:00 UTC
    assert evaluate(_df(up), lv, now=off_now).verdict_mod == VERDICT_HALF
    roll_now = datetime(2024, 1, 1, 22, 0, tzinfo=timezone.utc).timestamp()
    assert evaluate(_df(up), lv, now=roll_now, is_gold=True).verdict_mod == VERDICT_WAIT

    # Guard 5: ATR spike -> half (calm history then one violent bar)
    closes = [2000.0] * 60
    highs = [2001.0] * 59 + [2200.0]
    lows = [1999.0] * 59 + [1800.0]
    d = evaluate(_df(closes, highs, lows), lv, now=overlap_now)
    assert d.verdict_mod == VERDICT_HALF, d

    # Guard 6: swap-heavy gold kills net RR -> veto; triple-Wednesday is strictly worse
    si = {"contract_size": 100, "tick_value": 0.1, "spread": 240, "swap_long": -493.9}
    rr_single, _ = cost_aware_rr(lv, si, nights=1, triple_wed=False)
    rr_triple, _ = cost_aware_rr(lv, si, nights=1, triple_wed=True)
    assert rr_triple < rr_single, (rr_single, rr_triple)
    # cheap symbol on a setup WITH RR headroom passes; dear-swap symbol vetoes even on it.
    # (A setup sitting at exactly RR 2.0 vetoes on any cost — that's the guard working, so use lv_fat.)
    cheap = {"contract_size": 100, "tick_value": 0.1, "spread": 20, "swap_long": -5}
    assert evaluate(_df(up), lv_fat, now=overlap_now, symbol_info=cheap).verdict_mod == VERDICT_TRADE
    # heavy gold swap vetoes a standard RR-2.0 setup
    assert evaluate(_df(up), lv, now=overlap_now, symbol_info=si).verdict_mod == VERDICT_WAIT
    print("env_layer demo OK")


if __name__ == "__main__":
    demo()
