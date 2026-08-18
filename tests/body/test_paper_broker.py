"""PaperBroker: read-only real-broker passthrough (tick/symbol_info only, never send/positions)
+ its own append-only JSONL ledger."""
import json

import pytest

from body.paper_broker import PaperBroker


_DEFAULT_TICK = {"bid": 4000.00, "ask": 4000.24}


class FakeRealBroker:
    def __init__(self, tick=_DEFAULT_TICK):
        self._tick = tick
        self.send_called = False

    def tick(self, symbol):
        return self._tick

    def symbol_info(self, symbol):
        return {"point": 0.001, "digits": 3, "volume_min": 0.01, "volume_step": 0.01,
                "volume_max": 200.0}

    def send(self, request):    # must never be called by PaperBroker (NO REAL MONEY, D-03)
        self.send_called = True
        raise AssertionError("PaperBroker must never call send() on the real broker")


def test_tick_and_symbol_info_passthrough(tmp_path):
    real = FakeRealBroker()
    pb = PaperBroker(real, ledger_path=tmp_path / "ledger.jsonl")
    assert pb.tick("XAUUSDc") == {"bid": 4000.00, "ask": 4000.24}
    assert pb.symbol_info("XAUUSDc")["digits"] == 3


def test_never_calls_send_on_real_broker(tmp_path):
    real = FakeRealBroker()
    pb = PaperBroker(real, ledger_path=tmp_path / "ledger.jsonl")
    assert not hasattr(pb, "send")            # no send method at all — cannot place a real order
    assert real.send_called is False


def test_observed_spread_matches_live_ask_minus_bid(tmp_path):
    real = FakeRealBroker(tick={"bid": 4000.00, "ask": 4000.26})
    pb = PaperBroker(real, ledger_path=tmp_path / "ledger.jsonl")
    assert pb.observed_spread("XAUUSDc") == pytest.approx(0.26)


def test_observed_spread_none_when_feed_dead(tmp_path):
    real = FakeRealBroker(tick=None)
    pb = PaperBroker(real, ledger_path=tmp_path / "ledger.jsonl")
    assert pb.observed_spread("XAUUSDc") is None


def test_record_appends_jsonl_row(tmp_path):
    pb = PaperBroker(FakeRealBroker(), ledger_path=tmp_path / "ledger.jsonl")
    pb.record("XAUUSDc", "fill", side=1, entry=2005.2, sl=1994.8, target=2015.6,
             risk_dollars=1.0, reason="box breakout")
    rows = pb.read_ledger()
    assert len(rows) == 1
    assert rows[0]["event"] == "fill" and rows[0]["entry"] == 2005.2


def test_record_round_trips_partialed_into_ledger(tmp_path):
    pb = PaperBroker(FakeRealBroker(), ledger_path=tmp_path / "ledger.jsonl")
    pb.record("XAUUSDc", "exit", side=1, exit_price=2015.6, realized_R=0.97,
             reason="sl", partialed=True)
    rows = pb.read_ledger()
    assert rows[0]["partialed"] is True


def test_read_ledger_empty_when_no_file_yet(tmp_path):
    pb = PaperBroker(FakeRealBroker(), ledger_path=tmp_path / "ledger.jsonl")
    assert pb.read_ledger() == []


def test_ledger_is_append_only_across_multiple_records(tmp_path):
    pb = PaperBroker(FakeRealBroker(), ledger_path=tmp_path / "ledger.jsonl")
    pb.record("XAUUSDc", "fill", side=1, entry=2005.2, sl=1994.8, target=2015.6)
    pb.record("XAUUSDc", "exit", side=1, exit_price=1994.8, realized_R=-1.0, reason="sl")
    lines = (tmp_path / "ledger.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[1])["event"] == "exit"
