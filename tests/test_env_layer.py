"""Layer B — market environment guards (MT5 pivot §2). All offline: the news calendar is
stubbed, no network, no MT5. Asserts each guard veto/reduces on its own case + the cost model
folds swap (incl. triple-Wednesday) + the layer wires into analyze_coin without breaking crypto."""
import pandas as pd
import pytest

from analysis import env_layer, news_calendar
from analysis.env_layer import (EnvDecision, VERDICT_TRADE, VERDICT_WAIT, VERDICT_HALF,
                                 cost_aware_rr, evaluate, HALF)
from analysis.ta_advisor import Levels

# mid London–NY overlap (UTC 15:00) -> session guard neutral unless a test forces otherwise
OVERLAP_NOW = pd.Timestamp("2024-01-01 15:00", tz="UTC").timestamp()
LV = Levels(entry=2000.0, stop_loss=1960.0, target=2080.0, rr=2.0, verdict="trade")


def _df(closes, highs=None, lows=None):
    n = len(closes)
    idx = pd.date_range("2024-01-01", periods=n, freq="h")
    return pd.DataFrame({"open": closes, "high": highs or closes, "low": lows or closes,
                         "close": closes, "volume": [1.0] * n}, index=idx)


def _uptrend():
    return _df([float(x) for x in range(1800, 1800 + 260)])     # last close > MA200


# ── guard 1: regime (MA200) ──────────────────────────────────────────────────
def test_countertrend_below_ma200_waits():
    down = list(range(2050, 2050 - 250, -1))                     # last close < MA200
    assert evaluate(_df(down), LV, now=OVERLAP_NOW).verdict_mod == VERDICT_WAIT


def test_uptrend_passes_full():
    d = evaluate(_uptrend(), LV, now=OVERLAP_NOW)
    assert d.verdict_mod == VERDICT_TRADE and d.size_mult == 1.0


def test_regime_inert_on_short_history():
    # < MA_LEN bars: can't judge -> guard stays inert, doesn't veto
    short = [2000.0] * 50
    assert evaluate(_df(short), LV, now=OVERLAP_NOW).verdict_mod != VERDICT_WAIT


# ── guard 2: news blackout ────────────────────────────────────────────────────
def test_news_blackout_window_vetoes():
    ev = [{"ts": OVERLAP_NOW + 300, "impact": "High", "title": "NFP"}]   # +5 min
    assert evaluate(_uptrend(), LV, now=OVERLAP_NOW, news_events=ev).verdict_mod == VERDICT_WAIT


def test_news_approach_window_halves():
    ev = [{"ts": OVERLAP_NOW + 1800, "impact": "High", "title": "CPI"}]  # +30 min
    d = evaluate(_uptrend(), LV, now=OVERLAP_NOW, news_events=ev)
    assert d.verdict_mod == VERDICT_HALF and d.size_mult == HALF


def test_low_impact_news_ignored():
    ev = [{"ts": OVERLAP_NOW + 300, "impact": "Low", "title": "chatter"}]
    assert evaluate(_uptrend(), LV, now=OVERLAP_NOW, news_events=ev).verdict_mod == VERDICT_TRADE


# ── guard 3: session / spread / gold rollover ─────────────────────────────────
def test_outside_overlap_halves():
    off = pd.Timestamp("2024-01-01 03:00", tz="UTC").timestamp()
    assert evaluate(_uptrend(), LV, now=off).verdict_mod == VERDICT_HALF


def test_gold_rollover_vetoes():
    roll = pd.Timestamp("2024-01-01 22:00", tz="UTC").timestamp()
    assert evaluate(_uptrend(), LV, now=roll, is_gold=True).verdict_mod == VERDICT_WAIT


def test_blown_spread_vetoes():
    si = {"contract_size": 100, "tick_value": 0.1, "spread": 500, "swap_long": -5}
    d = evaluate(_uptrend(), LV, now=OVERLAP_NOW, symbol_info=si, spread_median=200)
    assert d.verdict_mod == VERDICT_WAIT


# ── guard 4: correlation ──────────────────────────────────────────────────────
def test_high_correlation_halves():
    df = _uptrend()
    held = {"XAUUSDm": df["close"].pct_change()}                 # perfectly correlated with itself
    d = evaluate(df, LV, now=OVERLAP_NOW, held_returns=held)
    assert d.verdict_mod == VERDICT_HALF


# ── guard 5: ATR vol targeting ────────────────────────────────────────────────
def test_atr_spike_halves():
    closes = [2000.0] * 60
    highs = [2001.0] * 59 + [2200.0]
    lows = [1999.0] * 59 + [1800.0]
    d = evaluate(_df(closes, highs, lows), LV, now=OVERLAP_NOW)
    assert d.verdict_mod == VERDICT_HALF and d.size_mult == HALF


# ── guard 6: cost-aware RR (the swap-sensitive money path) ────────────────────
GOLD = {"contract_size": 100, "tick_value": 0.1, "spread": 240, "swap_long": -493.9}


def test_swap_drags_net_rr_below_raw():
    net_rr, bd = cost_aware_rr(LV, GOLD, nights=1, triple_wed=False)
    assert net_rr < LV.rr                                        # costs always shrink RR
    assert bd["swap_cost"] > 0                                   # negative swap_long is a real cost


def test_triple_wednesday_is_worse():
    rr_single, bd1 = cost_aware_rr(LV, GOLD, nights=1, triple_wed=False)
    rr_triple, bd3 = cost_aware_rr(LV, GOLD, nights=1, triple_wed=True)
    assert bd3["swap_nights"] == 3 * bd1["swap_nights"]
    assert rr_triple < rr_single


def test_cost_rr_is_lot_invariant():
    a, _ = cost_aware_rr(LV, GOLD, lots=1.0)
    b, _ = cost_aware_rr(LV, GOLD, lots=7.0)
    assert a == b                                                # every term scales with lots


def test_expensive_swap_vetoes_trade():
    d = evaluate(_uptrend(), LV, now=OVERLAP_NOW, symbol_info=GOLD, nights=5, triple_wed=True)
    assert d.verdict_mod == VERDICT_WAIT
    assert any("net RR" in r for r in d.reasons)


def test_cheap_symbol_passes():
    # LV sits at exactly RR 2.0, so ANY cost vetoes it (the guard working as intended). A setup
    # with RR headroom and a cheap symbol clears the cost floor -> full trade.
    fat = Levels(entry=2000.0, stop_loss=1960.0, target=2120.0, rr=3.0, verdict="trade")
    cheap = {"contract_size": 100, "tick_value": 0.1, "spread": 20, "swap_long": -5}
    d = evaluate(_uptrend(), fat, now=OVERLAP_NOW, symbol_info=cheap)
    assert d.verdict_mod == VERDICT_TRADE


# ── news_calendar: cache + parse + degrade, no network ────────────────────────
def test_calendar_parses_high_impact_only(tmp_path):
    rows = [{"title": "Non-Farm Payrolls", "country": "USD", "impact": "High",
             "date": "2026-06-26T12:30:00+00:00"},
            {"title": "noise", "country": "EUR", "impact": "Low", "date": "2026-06-26T09:00:00+00:00"}]
    evs = news_calendar.high_impact_events(now=1000, cache_dir=tmp_path, fetcher=lambda s: rows)
    assert [e["title"] for e in evs] == ["Non-Farm Payrolls"]


def test_calendar_reuses_cache_within_ttl(tmp_path):
    rows = [{"title": "FOMC", "impact": "High", "date": "2026-06-26T18:00:00+00:00"}]
    news_calendar.high_impact_events(now=1000, cache_dir=tmp_path, fetcher=lambda s: rows)

    def _boom(s):
        raise AssertionError("refetched inside the weekly TTL")
    again = news_calendar.high_impact_events(now=1000 + 3600, cache_dir=tmp_path, fetcher=_boom)
    assert len(again) == 1


def test_calendar_degrades_to_empty(tmp_path):
    assert news_calendar.high_impact_events(now=0, cache_dir=tmp_path, fetcher=lambda s: None) == []


# ── wiring: analyze_coin runs the layer for MT5, stays inert for crypto ────────
def _ind(_df_):
    return {"price": 2000.0, "atr": 20.0, "rsi": 60.0, "volume_ok": True}


def test_analyze_coin_inert_without_env_fn():
    from analysis.analyze import analyze_coin
    res = analyze_coin("XAUUSDm", fetcher=lambda c: _uptrend(), indicators_fn=_ind,
                       llm_client=_FakeLLM(), now=OVERLAP_NOW)
    assert res["env"] is None and res["verdict"] == VERDICT_TRADE


def test_analyze_coin_env_veto_downgrades_verdict():
    from analysis.analyze import analyze_coin
    veto = lambda df, lv: EnvDecision(VERDICT_WAIT, 0.0, ["regime veto"])
    res = analyze_coin("XAUUSDm", fetcher=lambda c: _uptrend(), indicators_fn=_ind,
                       llm_client=_FakeLLM(), now=OVERLAP_NOW, env_fn=veto)
    assert res["verdict"] == VERDICT_WAIT and res["is_trade"] is False
    assert res["env"]["verdict_mod"] == VERDICT_WAIT


def test_analyze_coin_env_half_keeps_trade():
    from analysis.analyze import analyze_coin
    half = lambda df, lv: EnvDecision(VERDICT_HALF, HALF, ["outside overlap"])
    res = analyze_coin("XAUUSDm", fetcher=lambda c: _uptrend(), indicators_fn=_ind,
                       llm_client=_FakeLLM(), now=OVERLAP_NOW, env_fn=half)
    assert res["verdict"] == VERDICT_TRADE and res["is_trade"] is True
    assert res["env"]["size_mult"] == HALF


class _FakeLLM:
    """narrate() needs a client; keep it offline + deterministic."""
    def narrate(self, *a, **k):
        return "ทดสอบ"
    def __call__(self, *a, **k):
        return "ทดสอบ"


def test_demos_run():
    env_layer.demo()
    news_calendar.demo()
