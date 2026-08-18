"""body/paper_strategy.py — today's Asian-box plan for the live paper runner (Track A).

Reuses backtest.fable.strategy_d.StraddleStrategy.plan() UNMODIFIED — the exact box/relative-
filter/buffer logic F2 and Track B already validated — fed live box bars instead of historical
ones. This file's only job is fetching bars and handing them to that unchanged strategy; the
trading logic itself is not duplicated here (task-6.md #2: "เลือกทางที่สะอาดที่สุด", D-14 reuse
doctrine). Track A boundary forbids editing backtest/fable/* — importing from it is fine.
"""
import pandas as pd

from backtest.fable.engine import Bar
from backtest.fable.strategy_d import StraddleStrategy

BOX_END_HOUR = 6   # StraddleStrategy.plan() reads box = bars with hour < 6 UTC


def build_today_plan(provider, symbol, day_utc, *, buffer=0.0, max_attempts=1, bar_count=200):
    """day_utc: tz-naive pd.Timestamp at UTC midnight for the trading day being planned.
    Fetches M15 bars from `provider` and hands the ones that fall on `day_utc` to a fresh
    StraddleStrategy — mirrors run_backtest()'s per-session grouping without needing a full
    day's worth of history in one call.

    Returns (plan_or_None, strategy). plan is None when the strategy declines the day (news /
    range too narrow / too wide, D-12) — check strategy.skips for why, same as the backtest.
    """
    strat = StraddleStrategy(buffer=buffer, max_attempts=max_attempts)
    df = provider.fetch_ohlcv(symbol, resolution="15", count=bar_count)
    if df is None or df.empty:
        return None, strat
    day = pd.Timestamp(day_utc).normalize()
    frame = df.reset_index()
    frame = frame.rename(columns={frame.columns[0]: "time"})   # DatetimeIndex, name varies by provider
    bars = [Bar(pd.Timestamp(r.time), r.open, r.high, r.low, r.close)
            for r in frame.itertuples() if pd.Timestamp(r.time).normalize() == day]
    if not bars:
        return None, strat
    bars.sort(key=lambda b: b.time)
    return strat.plan(bars), strat
