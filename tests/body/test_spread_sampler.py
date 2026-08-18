import csv

import pytest

from body.spread_sampler import sample_once


class FakeTick:
    def __init__(self, bid, ask):
        self.bid, self.ask = bid, ask


class FakeMt5:
    def __init__(self, tick=None, raise_on="none"):
        self._tick = tick
        self._raise_on = raise_on
        self.selected = None

    def symbol_select(self, symbol, enable):
        if self._raise_on == "select":
            raise RuntimeError("terminal down")
        self.selected = (symbol, enable)

    def symbol_info_tick(self, symbol):
        if self._raise_on == "tick":
            raise RuntimeError("terminal down")
        return self._tick


def _read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_sample_once_writes_bid_ask_spread(tmp_path):
    path = tmp_path / "spread_samples.csv"
    mt5 = FakeMt5(tick=FakeTick(bid=4111.80, ask=4112.04))
    row = sample_once(path=path, now_iso="2026-07-24T12:00:00+00:00", mt5=mt5)
    assert row["spread_usd"] == pytest.approx(0.24, abs=1e-6)
    rows = _read_rows(path)
    assert len(rows) == 1
    assert rows[0]["bid"] == "4111.8"
    assert rows[0]["error"] == ""
    assert mt5.selected == ("XAUUSDc", True)


def test_sample_once_no_tick_writes_error_row_and_returns_none(tmp_path):
    path = tmp_path / "spread_samples.csv"
    mt5 = FakeMt5(tick=None)
    result = sample_once(path=path, now_iso="2026-07-24T12:00:00+00:00", mt5=mt5)
    assert result is None
    rows = _read_rows(path)
    assert len(rows) == 1
    assert rows[0]["error"]
    assert rows[0]["bid"] == ""


def test_sample_once_mt5_exception_does_not_raise(tmp_path):
    path = tmp_path / "spread_samples.csv"
    mt5 = FakeMt5(raise_on="tick")
    result = sample_once(path=path, now_iso="2026-07-24T12:00:00+00:00", mt5=mt5)   # must not raise
    assert result is None
    rows = _read_rows(path)
    assert len(rows) == 1
    assert "terminal down" in rows[0]["error"]


def test_sample_once_appends_multiple_rows(tmp_path):
    path = tmp_path / "spread_samples.csv"
    mt5 = FakeMt5(tick=FakeTick(bid=4000.0, ask=4000.24))
    sample_once(path=path, now_iso="2026-07-24T12:00:00+00:00", mt5=mt5)
    sample_once(path=path, now_iso="2026-07-24T12:15:00+00:00", mt5=mt5)
    rows = _read_rows(path)
    assert len(rows) == 2
    assert rows[1]["ts"] == "2026-07-24T12:15:00+00:00"
