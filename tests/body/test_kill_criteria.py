"""kill_criteria.evaluate — task-6.md #8 numbers, Rex-approved D-27. Pure function over the
paper ledger."""
from body.kill_criteria import evaluate, evaluate_track_r


def _exit_row(pnl, spread=None, ts=None):
    return {"event": "exit", "pnl_dollars": pnl, "observed_spread_usd": spread, "ts": ts}


def test_ok_when_nothing_breaches():
    rows = [_exit_row(0.5, 0.24), _exit_row(-0.3, 0.25)]
    check = evaluate(rows, account_size=100.0)
    assert check.status == "OK" and check.reasons == []


def test_spread_persistently_over_p99_triggers_stop():
    rows = [_exit_row(0.1, 0.27), _exit_row(0.1, 0.28)]     # D-27: N=2
    check = evaluate(rows, account_size=100.0)
    assert check.status == "STOP"
    assert any("cost model" in r for r in check.reasons)


def test_single_spread_spike_does_not_trigger_stop():
    rows = [_exit_row(0.1, 0.30), _exit_row(0.1, 0.24)]
    check = evaluate(rows, account_size=100.0)
    assert check.status == "OK"


def test_drawdown_over_backtest_max_triggers_stop():
    rows = [_exit_row(-25.0)]                     # 25% DD on $100 > 22.9% backtest maxDD
    check = evaluate(rows, account_size=100.0)
    assert check.status == "STOP"
    assert any("drawdown" in r for r in check.reasons)


def test_drawdown_within_backtest_max_is_ok():
    rows = [_exit_row(-20.0)]
    check = evaluate(rows, account_size=100.0)
    assert check.status == "OK"


def test_losing_streak_over_backtest_max_triggers_stop():
    rows = [_exit_row(-0.1) for _ in range(10)]   # 10 > backtest max 9
    check = evaluate(rows, account_size=1000.0)
    assert check.status == "STOP"
    assert any("losing streak" in r for r in check.reasons)


def test_losing_streak_resets_on_a_win():
    rows = [_exit_row(-0.1) for _ in range(9)] + [_exit_row(0.5)] + [_exit_row(-0.1) for _ in range(5)]
    check = evaluate(rows, account_size=1000.0)
    assert check.status == "OK"


def test_pipe_breaks_at_threshold_triggers_stop():
    check = evaluate([], account_size=100.0, pipe_breaks=3)
    assert check.status == "STOP"
    assert any("pipe broke" in r for r in check.reasons)


def test_pipe_breaks_below_threshold_is_ok():
    check = evaluate([], account_size=100.0, pipe_breaks=2)
    assert check.status == "OK"


def test_multiple_breaches_all_reported():
    rows = [_exit_row(-0.1) for _ in range(10)] + [_exit_row(-25.0)]
    check = evaluate(rows, account_size=100.0, pipe_breaks=3)
    assert check.status == "STOP"
    assert len(check.reasons) == 3   # losing streak + drawdown + pipe breaks


# ----------------------------------------------------------------- evaluate_track_r (task-9.md)

def test_track_r_ok_when_nothing_breaches():
    rows = [_exit_row(0.5, 0.24, "2026-07-22T08:00:00+00:00")]
    check = evaluate_track_r(rows, account_size=100.0, today="2026-07-22")
    assert check.status == "OK" and check.reasons == []


def test_track_r_reuses_spread_persistence_from_track_a():
    rows = [_exit_row(0.1, 0.27, "2026-07-22T08:00:00+00:00"),
            _exit_row(0.1, 0.28, "2026-07-22T09:00:00+00:00")]     # same N=2/p99 as D-27
    check = evaluate_track_r(rows, account_size=100.0, today="2026-07-22")
    assert check.status == "STOP"
    assert any("cost model" in r for r in check.reasons)


def test_track_r_15pct_drawdown_triggers_stop_not_22_9():
    rows = [_exit_row(-20.0, ts="2026-07-22T08:00:00+00:00")]   # 20% DD: under 22.9% but over 15%
    check = evaluate_track_r(rows, account_size=100.0, today="2026-07-22")
    assert check.status == "STOP"
    assert any("drawdown" in r for r in check.reasons)
    # the same ledger is fine under Track A's own threshold — confirms the numbers really differ
    assert evaluate(rows, account_size=100.0).status == "OK"


def test_track_r_drawdown_within_15pct_is_ok():
    rows = [_exit_row(-10.0, ts="2026-07-22T08:00:00+00:00")]
    check = evaluate_track_r(rows, account_size=100.0, today="2026-07-22")
    assert check.status == "OK"


def test_track_r_daily_stop_at_two_losses_today():
    rows = [_exit_row(-1.0, ts="2026-07-22T08:00:00+00:00"),
            _exit_row(-1.0, ts="2026-07-22T09:00:00+00:00")]
    check = evaluate_track_r(rows, account_size=1000.0, today="2026-07-22")
    assert check.status == "STOP"
    assert any("daily stop" in r for r in check.reasons)


def test_track_r_daily_stop_ignores_losses_on_other_days():
    rows = [_exit_row(-1.0, ts="2026-07-21T08:00:00+00:00"),
            _exit_row(-1.0, ts="2026-07-21T09:00:00+00:00")]
    check = evaluate_track_r(rows, account_size=1000.0, today="2026-07-22")
    assert check.status == "OK"


def test_track_r_daily_stop_does_not_use_track_a_all_time_streak():
    # 8 losing trades spread over 8 different days -> Track A's 9-streak never trips, and
    # Track R's daily-stop (per-day, not all-time) never sees 2 losses on the SAME day either.
    rows = [_exit_row(-0.1, ts=f"2026-07-{14+i:02d}T08:00:00+00:00") for i in range(8)]
    check = evaluate_track_r(rows, account_size=1000.0, today="2026-07-22")
    assert check.status == "OK"


def test_track_r_pipe_breaks_reused_from_track_a():
    check = evaluate_track_r([], account_size=100.0, pipe_breaks=3, today="2026-07-22")
    assert check.status == "STOP"
    assert any("pipe broke" in r for r in check.reasons)
