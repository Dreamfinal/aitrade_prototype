"""§11 invariants — INV-1..INV-5 (iron rules, must pass every build)."""
from analysis.analyze import analyze_coin
from analysis.ta_advisor import compute_levels
from config import MODELS, is_paid_endpoint


def test_inv1_free_first_no_paid_endpoint():
    assert all(not is_paid_endpoint(ep) for ep in MODELS.values())


def test_inv2_honest_disclaimer_and_no_guarantee(fake_fetcher, golden_indicators, liar_llm):
    r = analyze_coin("BTC", fetcher=fake_fetcher, indicators_fn=golden_indicators,
                     llm_client=liar_llm)
    assert "ไม่ใช่คำแนะนำการลงทุน" in r["disclaimer"]
    assert "confidence" in r
    # the verdict vocabulary never guarantees
    for banned in ("การันตี", "รับรองกำไร", "ชัวร์"):
        assert banned not in str(r["verdict"])


def test_inv3_llm_cannot_fabricate_numbers(fake_fetcher, golden_indicators, liar_llm, golden):
    r = analyze_coin("BTC", fetcher=fake_fetcher, indicators_fn=golden_indicators,
                     llm_client=liar_llm)
    assert r["target"] == golden["expected_target"]   # not the liar's 999,999
    assert r["stop_loss"] == golden["expected_sl"]


def test_inv4_no_auto_buy_path():
    import server
    paths = " ".join(getattr(r, "path", "") for r in server.app.routes).lower()
    assert "order" not in paths and "trade" not in paths


def test_inv5_numbers_deterministic_no_network():
    # same fixture in -> same numbers out, with zero network access
    a = compute_levels(100_000, 2_000, k=2.0, r=2.0)
    b = compute_levels(100_000, 2_000, k=2.0, r=2.0)
    assert (a.stop_loss, a.target, a.rr) == (b.stop_loss, b.target, b.rr) == (96_000, 109_503.76, 2.0)
