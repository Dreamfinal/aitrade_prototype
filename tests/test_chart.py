"""P7 chart payload assembler — pure fn turning an analyze result (BTC.json shape)
into the overlay contract the frontend draws (levels / situation / techniques / markers).

No network, no pandas: feed dict payloads in, assert the overlay dict out. The honest-empty
path (verdict 'รอ' -> target/stop_loss/RR = null, or missing ta_full) must never raise.
"""
from output.chart import chart_overlay


# A full "trade" payload (mirrors BTC.json's ta_full shape but with levels populated)
def _trade_payload():
    return {
        "coin": "ETH",
        "verdict": "trade",
        "entry": 100_000.0,
        "target": 108_000.0,
        "stop_loss": 96_000.0,
        "RR": 2.0,
        "ta_full": {
            "situation": "trending-up",
            "techniques": [
                {"name": "EMA cross", "rank": 2},
                {"name": "MACD", "rank": 1},
                {"name": "ADX", "rank": 3},
                {"name": "OBV", "rank": 4},
            ],
            "patterns": {
                "candlestick": {
                    "แท่งกลืน (engulfing)": True,
                    "ค้อน (hammer)": False,
                    "โดจิ (doji)": True,
                },
                "chart": {
                    "support": 95_000.0,
                    "resistance": 110_000.0,
                    "breakout": 109_500.0,
                    "double_top": False,
                    "double_bottom": False,
                },
            },
        },
    }


# The real BTC.json wait-payload: verdict 'รอ', target/stop_loss/RR all null
def _wait_payload():
    return {
        "coin": "BTC",
        "verdict": "รอ",
        "entry": 2_089_769.58,
        "target": None,
        "stop_loss": None,
        "RR": None,
        "ta_full": {
            "situation": "trending-down",
            "techniques": [
                {"name": "ตามเทรนด์ ขายเด้ง", "rank": 1},
                {"name": "รอจังหวะ", "rank": 2},
            ],
            "patterns": {
                "candlestick": {"แท่งกลืน (engulfing)": False, "ค้อน (hammer)": False},
                "chart": {"support": 2_039_000.0, "resistance": 2_194_525.91,
                          "breakout": None, "double_top": False, "double_bottom": False},
            },
        },
    }


# ---- levels --------------------------------------------------------------
def test_levels_pulls_entry_target_stop_rr():
    ov = chart_overlay(_trade_payload())
    assert ov["levels"] == {"entry": 100_000.0, "target": 108_000.0,
                            "stop_loss": 96_000.0, "RR": 2.0}


def test_wait_verdict_target_null_is_passed_through_not_crash():
    # verdict 'รอ' -> target/stop_loss/RR None must survive as None (frontend skips the line)
    ov = chart_overlay(_wait_payload())
    assert ov["levels"]["entry"] == 2_089_769.58
    assert ov["levels"]["target"] is None
    assert ov["levels"]["stop_loss"] is None
    assert ov["levels"]["RR"] is None


# ---- situation -----------------------------------------------------------
def test_situation_label_from_ta_full():
    assert chart_overlay(_trade_payload())["situation"] == "trending-up"


# ---- techniques top-3 sorted by rank -------------------------------------
def test_techniques_top3_sorted_by_rank():
    ov = chart_overlay(_trade_payload())
    names = [t["name"] for t in ov["techniques"]]
    assert names == ["MACD", "EMA cross", "ADX"]   # ranks 1,2,3 — OBV(4) dropped
    assert len(ov["techniques"]) == 3


# ---- candlestick markers: only the patterns that fired (True) ------------
def test_candlestick_markers_only_true_ones():
    ov = chart_overlay(_trade_payload())
    assert set(ov["patterns"]["candlestick"]) == {"แท่งกลืน (engulfing)", "โดจิ (doji)"}


def test_candlestick_markers_empty_when_none_fired():
    ov = chart_overlay(_wait_payload())
    assert ov["patterns"]["candlestick"] == []


# ---- chart S/R/breakout: only non-null numeric levels --------------------
def test_chart_levels_include_support_resistance_breakout():
    ov = chart_overlay(_trade_payload())
    assert ov["patterns"]["chart"] == {"support": 95_000.0, "resistance": 110_000.0,
                                       "breakout": 109_500.0}


def test_chart_breakout_null_dropped():
    ov = chart_overlay(_wait_payload())
    assert ov["patterns"]["chart"] == {"support": 2_039_000.0, "resistance": 2_194_525.91}
    assert "breakout" not in ov["patterns"]["chart"]


# ---- honest empty: missing ta_full / empty payload must not raise --------
def test_missing_ta_full_honest_empty():
    ov = chart_overlay({"coin": "X", "entry": 1, "target": 2, "stop_loss": 0, "RR": 2.0})
    assert ov["situation"] is None
    assert ov["techniques"] == []
    assert ov["patterns"] == {"candlestick": [], "chart": {}}
    assert ov["levels"]["entry"] == 1          # levels still come from the top-level payload


def test_empty_payload_honest_empty():
    ov = chart_overlay({})
    assert ov["levels"] == {"entry": None, "target": None, "stop_loss": None, "RR": None}
    assert ov["situation"] is None
    assert ov["techniques"] == []
    assert ov["patterns"] == {"candlestick": [], "chart": {}}


def test_none_payload_honest_empty():
    ov = chart_overlay(None)
    assert ov["situation"] is None
    assert ov["techniques"] == []
