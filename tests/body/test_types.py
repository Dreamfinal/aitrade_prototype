from body.types import SensePacket, ExecResult


def test_sensepacket_holds_numbers_and_chart_paths():
    p = SensePacket(symbol="XAUUSD", ts=123, numbers={"price": 4000.0},
                    charts={"H1": "/tmp/h1.png"})
    assert p.symbol == "XAUUSD"
    assert p.numbers["price"] == 4000.0
    assert p.charts["H1"].endswith(".png")


def test_execresult_defaults_for_a_skip():
    r = ExecResult(status="skipped", ticket=None, fill_price=None,
                   slippage=0.0, retcode=0, reconciled=False, reasons=["kill_switch"])
    assert r.status == "skipped"
    assert r.reasons == ["kill_switch"]
