"""§2 data_provider base — symbol normalize (the THB_BTC<->BTC_THB trap) + DP-5
rate limiter. pandas-free, runs now."""
from data_provider.base import TokenBucket, to_history_symbol, to_market_symbol


def test_history_symbol_normalizes_both_directions():
    # spike-p0.md §1: tradingview/history wants BTC_THB
    assert to_history_symbol("BTC") == "BTC_THB"
    assert to_history_symbol("THB_BTC") == "BTC_THB"     # reversed from market/symbols
    assert to_history_symbol("BTC_THB") == "BTC_THB"
    assert to_history_symbol("eth") == "ETH_THB"


def test_market_symbol_normalizes_both_directions():
    assert to_market_symbol("BTC") == "THB_BTC"
    assert to_market_symbol("BTC_THB") == "THB_BTC"
    assert to_market_symbol("THB_BTC") == "THB_BTC"


def test_dp5_token_bucket_throttles_over_rate():
    slept = []
    clock = iter([0, 0, 0, 0, 0, 0])  # no real time passes -> bucket can't refill

    def fake_clock():
        return next(clock)

    tb = TokenBucket(rate=5, capacity=2, sleep=slept.append, clock=fake_clock)
    tb.take()   # 2 -> 1
    tb.take()   # 1 -> 0
    tb.take()   # 0 -> must wait
    assert slept and slept[-1] > 0
