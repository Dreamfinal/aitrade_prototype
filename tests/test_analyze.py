"""§6 analyze — AN-1..AN-5 (structured result; numbers traced to ta_advisor)."""
from analysis.analyze import analyze_coin


def test_an1_result_has_all_fields(fake_fetcher, golden_indicators, liar_llm):
    r = analyze_coin("BTC", fetcher=fake_fetcher, indicators_fn=golden_indicators,
                     llm_client=liar_llm)
    for f in ("verdict", "score", "entry", "target", "stop_loss", "RR",
              "confidence", "sources", "disclaimer"):
        assert f in r


def test_an2_disclaimer_present(fake_fetcher, golden_indicators):
    r = analyze_coin("BTC", fetcher=fake_fetcher, indicators_fn=golden_indicators,
                     llm_client=lambda *a: "ok")
    assert "ไม่ใช่คำแนะนำการลงทุน" in r["disclaimer"]


def test_an3_numbers_from_ta_not_llm(fake_fetcher, golden_indicators, liar_llm, golden):
    # liar_llm screams "เป้า 999,999" — result must still equal the formula output
    r = analyze_coin("BTC", fetcher=fake_fetcher, indicators_fn=golden_indicators,
                     llm_client=liar_llm)
    assert r["entry"] == golden["entry"]
    assert r["stop_loss"] == golden["expected_sl"]
    assert r["target"] == golden["expected_target"]
    assert r["RR"] == golden["expected_rr"]
    assert "999,999" not in str(r["target"])


def test_an4_fetch_fail_returns_status_not_throw(golden_indicators):
    def boom(coin):
        raise ConnectionError("bitkub down")
    r = analyze_coin("BTC", fetcher=boom, indicators_fn=golden_indicators,
                     llm_client=lambda *a: "ok")
    assert r["verdict"] == "ข้อมูลไม่พอ"
    assert r["entry"] is None


def test_an4_empty_data_returns_status():
    r = analyze_coin("BTC", fetcher=lambda c: None,
                     indicators_fn=lambda df: {}, llm_client=lambda *a: "ok")
    assert r["verdict"] == "ข้อมูลไม่พอ"


def test_an5_no_buy_action_field(fake_fetcher, golden_indicators):
    r = analyze_coin("BTC", fetcher=fake_fetcher, indicators_fn=golden_indicators,
                     llm_client=lambda *a: "ok")
    assert not any(k in r for k in ("order", "buy", "place_order", "execute"))
