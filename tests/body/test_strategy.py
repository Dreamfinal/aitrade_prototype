"""decide() disarmed (Track A, D-04 pre-check): always flat, no matter the packet."""
from body.strategy import decide
from body.types import SensePacket


def _pkt(signal=None, error=None):
    numbers = {"signal": signal} if signal else {}
    if error:
        numbers["error"] = error
    return SensePacket("XAUUSDm", 1719600000, numbers, {})


def test_disarmed_rejects_long_signal_that_used_to_fire():
    s = {"action": "long", "size": 999.0, "entry": 4000.0, "sl": 3960.0, "target": 4080.0, "rr": 2.0}
    assert decide(_pkt(s)) is None


def test_disarmed_rejects_short_flat_and_error():
    assert decide(_pkt({"action": "short", "entry": 4000.0, "sl": 4040.0, "target": 3920.0, "rr": 2.0})) is None
    assert decide(_pkt({"action": "flat", "entry": 4000.0, "sl": 4000.0, "target": 4000.0, "rr": 0.0})) is None
    assert decide(_pkt(error="terminal ปิด")) is None


def test_disarmed_rejects_empty_packet():
    assert decide(SensePacket("XAUUSDm", 0, {}, {})) is None
