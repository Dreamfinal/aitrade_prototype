"""TA Advisor — level calculator (entry / stop-loss / target / RR), ATR-based.

P1 scope = level calculator ONLY. The 6-state classifier + 1-5-x ranker are P3.
Every number here is deterministic arithmetic on (price, ATR) — never from an LLM
(INV-3). Golden fixture (TEST_PLAN §1): entry 100k, ATR 2k, k=2, R=2
  => SL 96,000 · target 109,503.76 (raw 108,000 + round-trip fee) · net RR 2.0
"""
from dataclasses import dataclass

from analysis import patterns

K_MIN, K_MAX = 1.5, 2.0   # ATR multiplier band (Design §3)
RR_MIN = 2.0              # minimum risk:reward (Design §3)
FEE_PCT = 0.0025          # Bitkub spot fee per side (0.25% maker & taker, flat — bitkub.com/fee, 2026-06).
                          # folded into target/RR so a signal still nets 2:1 AFTER the round-trip fee (honest #4).

# ── P3 §1.4 situation classifier thresholds ──────────────────────────────
ADX_TREND = 25.0   # ADX>=25 -> a trend has strength
ADX_RANGE = 20.0   # ADX<20  -> no trend (range)
RSI_HOT, RSI_COLD = 70.0, 30.0
STOCH_HOT, STOCH_COLD = 80.0, 20.0

VERDICT_TRADE = "trade"
VERDICT_WAIT = "รอ"       # no-trade (low-vol / ATR=0 / RR<2)


@dataclass
class Levels:
    entry: float
    stop_loss: float | None
    target: float | None
    rr: float | None
    verdict: str


def clamp_k(k):
    """TA-4: keep k inside 1.5–2.0 so SL never blows out."""
    return max(K_MIN, min(K_MAX, k))


def compute_levels(entry, atr, k=2.0, r=RR_MIN, volume_ok=True, fee=FEE_PCT):
    """Long-setup levels, NET of the Bitkub round-trip trading fee. 'รอ' (no levels) when unsafe.

    TA-5: ATR<=0 -> wait (no div-by-zero, no RR=inf).
    TA-7: low volume / unclear -> wait.
    TA-3: if achievable NET RR < 2 -> wait (don't force a signal).
    TA-2: when trading, guarantees SL < entry < target.

    Fee model: you pay `fee` on the notional both entering AND exiting, so realised risk is
    bigger and realised reward smaller than the raw price gaps. The target is pushed out so
    NET reward = r × NET risk — the sell point already budgets the ~0.5% round-trip, and the
    reported RR is after fees. The stop stays at the ATR market level (fee doesn't move where
    the setup is invalid). `fee=0` reproduces the raw price-only levels (golden §1: target 108,000).
    """
    if atr <= 0 or not volume_ok:
        return Levels(entry, None, None, None, VERDICT_WAIT)

    k = clamp_k(k)
    sl = entry - k * atr
    net_risk = (entry - sl) + fee * (entry + sl)                        # loss incl. fee on both legs
    target = round((r * net_risk + entry * (1 + fee)) / (1 - fee), 2)   # solved so net_reward = r·net_risk
    net_reward = (target - entry) - fee * (entry + target)
    rr = round(net_reward / net_risk, 4)                               # NET risk:reward (after fees)

    if rr < RR_MIN:
        return Levels(entry, sl, target, rr, VERDICT_WAIT)
    return Levels(entry, sl, target, rr, VERDICT_TRADE)


# ── P3 §1.4 — situation classifier (6 states, pure rules on the indicator dict) ──
TRENDING_UP = "trending-up"
TRENDING_DOWN = "trending-down"
RANGING = "ranging"
BREAKOUT = "breakout"
OVERBOUGHT = "overbought"
OVERSOLD = "oversold"
UNKNOWN = "unknown"        # not enough warmed indicators to judge


def classify(ind):
    """Indicator dict -> {situation, why}. Deterministic rules, testable, never an LLM.

    Priority (first match wins): breakout > overbought/oversold > trend > range.
    `ind` is summarize()'s output; `ind['breakout']` ('up'/'down'/None) is injected by
    ta_full from chart patterns. Missing/None scalars (short history) -> 'unknown'.
    """
    adx = ind.get("adx")
    pdi = ind.get("plus_di")
    mdi = ind.get("minus_di")
    rsi = ind.get("rsi")
    stoch = ind.get("stoch_k")
    breakout = ind.get("breakout")

    if breakout == "up":
        return {"situation": BREAKOUT, "why": "ราคาทะลุแนวต้าน (breakout ขึ้น)"}
    if breakout == "down":
        return {"situation": BREAKOUT, "why": "ราคาหลุดแนวรับ (breakout ลง)"}

    hot = (rsi is not None and rsi > RSI_HOT) or (stoch is not None and stoch > STOCH_HOT)
    cold = (rsi is not None and rsi < RSI_COLD) or (stoch is not None and stoch < STOCH_COLD)
    if hot and not cold:
        return {"situation": OVERBOUGHT, "why": f"RSI/Stoch สูง (RSI={rsi}, Stoch={stoch}) — ซื้อมากเกิน"}
    if cold and not hot:
        return {"situation": OVERSOLD, "why": f"RSI/Stoch ต่ำ (RSI={rsi}, Stoch={stoch}) — ขายมากเกิน"}

    if adx is not None and pdi is not None and mdi is not None:
        if adx >= ADX_TREND and pdi > mdi:
            return {"situation": TRENDING_UP, "why": f"ADX={round(adx,1)}≥25 และ +DI>−DI — เทรนด์ขาขึ้น"}
        if adx >= ADX_TREND and mdi > pdi:
            return {"situation": TRENDING_DOWN, "why": f"ADX={round(adx,1)}≥25 และ −DI>+DI — เทรนด์ขาลง"}
        if adx < ADX_RANGE:
            return {"situation": RANGING, "why": f"ADX={round(adx,1)}<20 — ไม่มีเทรนด์ (ออกข้าง)"}
        return {"situation": RANGING, "why": f"ADX={round(adx,1)} กลาง ๆ — ยังไม่เกิดเทรนด์ชัด"}

    return {"situation": UNKNOWN, "why": "ข้อมูลอินดิเคเตอร์ยังไม่พอจำแนกสภาพตลาด"}


# ── P3 §1.5 / P7.3 — technique ranker (situation -> ranked techniques + avoid) ──
# Content is owner-approved canon (P7.3 §2, ทางเลือก ก): each state gets ranked
# techniques 1..N (rank 1 = most fitting) AND an "avoid" (x ห้ามใช้) list. Every
# ranked entry is a *suggestion with a confidence band*, never a guarantee (risk #2/#3).
_CONF = {1: "ความเชื่อมั่น: สูง", 2: "ความเชื่อมั่น: ปานกลาง", 3: "ความเชื่อมั่น: ต่ำ"}

# {state: {"ranked": [(name, rank, [indicators]), ...], "avoid": [str, ...]}}
TECHNIQUE_MAP = {
    TRENDING_UP: {
        "ranked": [
            ("EMA/SMA ตัดขึ้น", 1, ["EMA", "SMA"]),
            ("MACD", 2, ["MACD"]),
            ("ADX", 3, ["ADX"]),
            ("OBV / volume", 4, ["OBV"]),
            ("Engulfing ตามเทรนด์", 5, ["Engulfing"]),
        ],
        "avoid": ["RSI overbought (ไล่ซื้อยอด)", "สวนเทรนด์ mean-reversion"],
    },
    TRENDING_DOWN: {
        "ranked": [
            ("EMA/SMA ตัดลง", 1, ["EMA", "SMA"]),
            ("MACD", 2, ["MACD"]),
            ("ADX", 3, ["ADX"]),
            ("Shooting Star", 4, ["Shooting Star"]),
            ("volume", 5, []),
        ],
        "avoid": ["ช้อน RSI oversold รีบเกิน"],
    },
    RANGING: {
        "ranked": [
            ("แนวรับ-แนวต้าน", 1, ["S/R"]),
            ("RSI", 2, ["RSI"]),
            ("Bollinger", 3, ["BB"]),
            ("Stochastic", 4, ["STOCH"]),
            ("Doji ขอบกรอบ", 5, ["Doji"]),
        ],
        "avoid": ["MACD cross", "ไล่ breakout"],
    },
    BREAKOUT: {
        "ranked": [
            ("volume ยืนยัน", 1, []),
            ("จุด breakout", 2, ["S/R"]),
            ("ATR (คุม SL)", 3, ["ATR14"]),
            ("MACD", 4, ["MACD"]),
            ("OBV", 5, ["OBV"]),
        ],
        "avoid": ["RSI overbought", "สวนกลับ mean-reversion"],
    },
    OVERBOUGHT: {
        "ranked": [
            ("รอ/ระวังกลับตัว", 1, []),
            ("ขายทำกำไร (ถ้าถือ)", 2, []),
            ("ดู divergence", 3, ["RSI", "MACD"]),
            ("Bollinger ขอบบน", 4, ["BB"]),
            ("เช็ค volume", 5, []),
        ],
        "avoid": ["ไล่ซื้อตาม", "FOMO"],
    },
    OVERSOLD: {
        "ranked": [
            ("หาจังหวะรีบาวด์", 1, []),
            ("รอยืนยันกลับตัวก่อนช้อน", 2, []),
            ("ดู divergence", 3, ["RSI", "MACD"]),
            ("แนวรับ", 4, ["S/R"]),
            ("volume ยืนยัน", 5, []),
        ],
        "avoid": ["ขายตามแรงตกใจ (panic)", "short ตอนนี้"],
    },
    UNKNOWN: {
        "ranked": [
            ("รอ (no-trade)", 1, []),
            ("แนวรับ-แนวต้าน", 2, ["S/R"]),
            ("เฝ้า volume", 3, []),
        ],
        "avoid": ["ทุกสัญญาณเข้าซื้อ"],
    },
}


def rank_techniques(situation):
    """situation -> [{name, rank, note, indicators_used}] (rank 1 first). Honest band, no guarantee."""
    rows = TECHNIQUE_MAP.get(situation, TECHNIQUE_MAP[UNKNOWN])["ranked"]
    return [
        {"name": name, "rank": rank,
         "note": f"แนะนำเชิงเทคนิค ({_CONF.get(rank, _CONF[3])}) — ไม่การันตีผล",
         "indicators_used": inds}
        for name, rank, inds in sorted(rows, key=lambda r: r[1])
    ]


def avoid_techniques(situation):
    """situation -> [str, ...] — what NOT to do (canon 'x ห้ามใช้'). UNKNOWN fallback."""
    return list(TECHNIQUE_MAP.get(situation, TECHNIQUE_MAP[UNKNOWN])["avoid"])


def ta_full(ind, df):
    """Full TA read: situation + why + ranked techniques + patterns.

    Pure compute, LLM-free (INV-3). Robust to short/garbage df (patterns degrade to
    empty, classify falls back to 'unknown') so analyze never crashes on thin data.
    """
    try:
        candle = patterns.candlestick(df)
        chart = patterns.chart_patterns(df)
    except Exception:
        candle, chart = {}, {"support": None, "resistance": None, "breakout": None,
                             "double_top": False, "double_bottom": False}
    enriched = dict(ind)
    enriched["breakout"] = chart.get("breakout")
    sit = classify(enriched)
    return {
        "situation": sit["situation"],
        "why": sit["why"],
        "techniques": rank_techniques(sit["situation"]),
        "avoid": avoid_techniques(sit["situation"]),   # P7.3: canon 'x ห้ามใช้' for the selector
        "patterns": {"candlestick": candle, "chart": chart},
        "disclaimer": "บทวิเคราะห์เทคนิค ไม่ใช่คำแนะนำการลงทุน",
    }


def demo():
    """ponytail self-check: golden fixture must hold exactly."""
    lv = compute_levels(100_000, 2_000, k=2.0, r=2.0)
    assert lv.stop_loss == 96_000, lv
    assert lv.target == 109_503.76, lv          # 108,000 raw, pushed out to cover the round-trip fee
    assert lv.rr == 2.0, lv                      # net RR (after fee) still 2:1 by construction
    assert lv.stop_loss < lv.entry < lv.target
    assert lv.verdict == VERDICT_TRADE
    # fee=0 reproduces the raw price-only golden target (no fee budgeted)
    assert compute_levels(100_000, 2_000, fee=0.0).target == 108_000
    # edge: ATR=0 -> wait, no levels, no crash
    assert compute_levels(100_000, 0).verdict == VERDICT_WAIT
    # edge: k clamped
    assert compute_levels(100_000, 2_000, k=5.0).stop_loss == 96_000

    # P3 classifier — each of the 6 states reachable from a clean rule
    assert classify({"adx": 30, "plus_di": 25, "minus_di": 10})["situation"] == TRENDING_UP
    assert classify({"adx": 30, "plus_di": 10, "minus_di": 25})["situation"] == TRENDING_DOWN
    assert classify({"adx": 12, "plus_di": 15, "minus_di": 14})["situation"] == RANGING
    assert classify({"rsi": 82})["situation"] == OVERBOUGHT
    assert classify({"rsi": 18})["situation"] == OVERSOLD
    assert classify({"breakout": "up"})["situation"] == BREAKOUT
    assert classify({})["situation"] == UNKNOWN
    # ranker: rank 1 first, every note carries the no-guarantee band
    techs = rank_techniques(TRENDING_UP)
    assert techs[0]["rank"] == 1 and all("ไม่การันตี" in t["note"] for t in techs)
    assert techs[0]["name"] == "EMA/SMA ตัดขึ้น"            # canon rank-1
    # P7.3: every canon state names what to avoid (x ห้ามใช้)
    for s in (TRENDING_UP, TRENDING_DOWN, RANGING, BREAKOUT, OVERBOUGHT, OVERSOLD, UNKNOWN):
        assert avoid_techniques(s), s
    print("ta_advisor demo OK")


if __name__ == "__main__":
    demo()
