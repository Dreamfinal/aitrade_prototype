"""build_today_plan feeds live-shaped bars into the UNMODIFIED StraddleStrategy.plan() —
proves the live adapter hands D exactly the bars it expects, nothing more."""
import pandas as pd

from body.paper_strategy import build_today_plan


class FakeProvider:
    """fetch_ohlcv shaped like MT5Provider/BitkubProvider: DatetimeIndex + OHLCV columns."""
    def __init__(self, bars):
        self._bars = bars

    def fetch_ohlcv(self, symbol, resolution="15", count=200):
        idx = pd.DatetimeIndex([b[0] for b in self._bars])
        return pd.DataFrame({
            "open": [b[1] for b in self._bars], "high": [b[2] for b in self._bars],
            "low": [b[3] for b in self._bars], "close": [b[4] for b in self._bars],
            "volume": [1] * len(self._bars),
        }, index=idx)


def _box_bars(day="2026-07-21", rng=(1995.0, 2005.0)):
    """24 M15 bars 00:00-05:45 UTC spanning `rng`, then a few post-06:00 tail bars (plan() only
    reads the box <06:00 but real fetches always include some post-box bars too)."""
    lo, hi = rng
    bars = [(pd.Timestamp(f"{day} 00:00") + pd.Timedelta(minutes=15 * i), 2000.0, hi, lo, 2000.0)
            for i in range(24)]
    bars += [(pd.Timestamp(f"{day} 06:00") + pd.Timedelta(minutes=15 * i), 2000.0, 2001.0, 1999.0, 2000.0)
             for i in range(4)]
    return bars


def test_builds_plan_when_range_passes_relative_filter():
    provider = FakeProvider(_box_bars())
    plan, strat = build_today_plan(provider, "XAUUSDc", pd.Timestamp("2026-07-21"))
    assert plan is not None
    assert len(plan.orders) == 2
    assert {o.group for o in plan.orders} == {"D"}


def test_returns_none_and_records_skip_reason_when_range_too_narrow():
    provider = FakeProvider(_box_bars(rng=(1999.8, 2000.2)))   # range 0.4, below floor
    plan, strat = build_today_plan(provider, "XAUUSDc", pd.Timestamp("2026-07-21"))
    assert plan is None
    assert strat.skips["range_narrow"] == 1


def test_none_when_provider_has_no_data():
    class EmptyProvider:
        def fetch_ohlcv(self, *a, **k):
            return None
    plan, strat = build_today_plan(EmptyProvider(), "XAUUSDc", pd.Timestamp("2026-07-21"))
    assert plan is None


def test_filters_bars_to_the_requested_day_only():
    yesterday_and_today = _box_bars(day="2026-07-20") + _box_bars(day="2026-07-21")
    provider = FakeProvider(yesterday_and_today)
    plan, strat = build_today_plan(provider, "XAUUSDc", pd.Timestamp("2026-07-21"))
    assert plan is not None
    assert plan.active_from == pd.Timestamp("2026-07-21 06:00")
