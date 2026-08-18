"""P3 ก้อน B — PAT-*: candlestick (reuse pandas-ta-classic) + chart patterns (pure heuristic).
Golden fixtures crafted so each pattern provably fires/abstains. Needs the pandas stack."""
import pytest

pd = pytest.importorskip("pandas")
np = pytest.importorskip("numpy")
pytest.importorskip("pandas_ta_classic")

from analysis import patterns


def _df(o, h, l, c, v=None):
    n = len(c)
    v = [1000.0] * n if v is None else v
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "volume": v})


# ── candlestick (reuse-lib) ─────────────────────────────────────────────────
def _engulfing_df():
    # 38 flat bars then small red + big green engulfing on the last bar
    o = [10.0] * 38 + [9.9, 9.7]
    c = [10.0] * 38 + [9.8, 10.3]
    h = [x + 0.2 for x in o]
    l = [x - 0.3 for x in o]
    return _df(o, h, l, c)


def test_pat_candlestick_returns_all_six_flags():
    out = patterns.candlestick(_engulfing_df())
    assert set(out) == set(patterns.CANDLES.values())     # six Thai-labelled flags
    assert all(isinstance(v, bool) for v in out.values())


def test_pat_engulfing_fires_on_last_bar():
    out = patterns.candlestick(_engulfing_df())
    assert out["แท่งกลืน (engulfing)"] is True             # golden: known engulfing


def test_pat_no_pattern_on_flat_series():
    flat = _df([10.0] * 40, [10.2] * 40, [9.8] * 40, [10.0] * 40)
    out = patterns.candlestick(flat)
    assert out["แท่งกลืน (engulfing)"] is False            # nothing to engulf


def test_pat_candlestick_short_history_no_throw():
    short = _df([1, 2], [1, 2], [1, 2], [1, 2])
    out = patterns.candlestick(short)
    assert all(v is False for v in out.values())


# ── chart patterns (pure heuristic) ─────────────────────────────────────────
def test_pat_support_resistance_from_swings():
    # symmetric triangle wave: clear swing highs ~110, swing lows ~90
    base = list(100 + 10 * np.sin(np.linspace(0, 6 * np.pi, 90)))
    cp = patterns.chart_patterns(_df(base, [x + 0.5 for x in base],
                                     [x - 0.5 for x in base], base))
    assert cp["resistance"] is not None and cp["support"] is not None
    assert cp["resistance"] > cp["support"]


def test_pat_breakout_up_when_close_above_resistance():
    # rising staircase that ends with a decisive new high above the last swing high
    base = [100, 102, 101, 104, 103, 106, 105, 108, 107, 110] * 6
    base = base + [95, 120]            # dip (forms a swing) then break to a new high
    df = _df(base, [x + 0.5 for x in base], [x - 0.5 for x in base], base)
    cp = patterns.chart_patterns(df, span=2)
    assert cp["breakout"] == "up"


def test_pat_breakout_down_when_close_below_support():
    base = [110, 108, 109, 106, 107, 104, 105, 102, 103, 100] * 6
    base = base + [115, 80]            # bounce (swing) then break to a new low
    df = _df(base, [x + 0.5 for x in base], [x - 0.5 for x in base], base)
    cp = patterns.chart_patterns(df, span=2)
    assert cp["breakout"] == "down"


def test_pat_double_top_and_bottom_on_repeating_wave():
    # a clean repeating wave has equal-height peaks and equal-depth troughs
    base = list(100 + 5 * np.sin(np.linspace(0, 6 * np.pi, 90)))
    cp = patterns.chart_patterns(_df(base, [x + 0.2 for x in base],
                                     [x - 0.2 for x in base], base))
    assert cp["double_top"] is True
    assert cp["double_bottom"] is True


def test_pat_no_double_on_monotonic_trend():
    base = [float(i) for i in range(90)]      # strictly rising: no equal peaks
    cp = patterns.chart_patterns(_df(base, [x + 0.2 for x in base],
                                     [x - 0.2 for x in base], base))
    assert cp["double_top"] is False


def test_pat_chart_short_history_no_throw():
    cp = patterns.chart_patterns(_df([1, 2], [1, 2], [1, 2], [1, 2]))
    assert cp["breakout"] is None and cp["support"] is None


# ── candlestick_markers (P7.2: per-bar markers across the series, not just last) ──
def test_pat_markers_flag_the_actual_engulfing_bar():
    ms = patterns.candlestick_markers(_engulfing_df())     # engulfing crafted on bar 39
    eng = [m for m in ms if m["label"] == "แท่งกลืน (engulfing)"]
    assert eng and eng[-1]["idx"] == 39                    # the real bar, not just {label: True}
    assert eng[-1]["dir"] == 1                             # bullish engulfing -> +1
    assert set(ms[0]) == {"idx", "dir", "label"}


def test_pat_markers_scan_whole_series_not_only_last():
    # two engulfings, one at bar 19 and one at bar 39 (candlestick() would see only #39)
    o = ([10.0] * 18 + [9.9, 9.7]) * 2
    c = ([10.0] * 18 + [9.8, 10.3]) * 2
    h = [x + 0.2 for x in o]
    l = [x - 0.3 for x in o]
    idxs = sorted(m["idx"] for m in patterns.candlestick_markers(_df(o, h, l, c))
                  if m["label"] == "แท่งกลืน (engulfing)")
    assert 19 in idxs and 39 in idxs                       # both fired, not only the last


def test_pat_markers_short_history_no_throw():
    assert patterns.candlestick_markers(_df([1, 2], [1, 2], [1, 2], [1, 2])) == []


def test_pat_demo_self_check():
    patterns.demo()      # must not raise
