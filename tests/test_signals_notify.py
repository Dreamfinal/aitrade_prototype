"""P5 ก้อน B — desktop push notifier (thin shell toast). SIG-PUSH-*.

push(signal) fires a PowerShell toast on the running machine (no new dep, P5_GATE §2).
Tests monkeypatch the shell call so nothing pops; degrade-on-fail = a dead toast never
sinks the run. Red until `signals/notify.py` exists. Contract for Dex: notify must call
`subprocess.run` at module scope (so `notify.subprocess.run` is patchable).
"""
from config import DISCLAIMER
from signals import notify
from tests._fixtures_signals import signal


def _blob(rec):
    """Flatten a recorded call into one searchable string (cmd may be list or str)."""
    args, kwargs = rec
    return " ".join(str(a) for a in args) + " " + " ".join(f"{k}={v}" for k, v in kwargs.items())


def test_sig_push_invokes_shell_with_coin_type_disclaimer(monkeypatch):
    rec = {}
    monkeypatch.setattr(notify.subprocess, "run",
                        lambda *a, **k: rec.setdefault("call", (a, k)))
    notify.push(signal(coin="BTC", type="price_level"))
    blob = _blob(rec["call"])
    assert "BTC" in blob                                    # coin
    assert "price_level" in blob                            # type
    assert "ไม่ใช่คำแนะนำการลงทุน" in blob or DISCLAIMER in blob   # disclaimer carried


def test_sig_push_does_not_pop_a_real_toast(monkeypatch):
    # the shell seam is fully patched -> zero real subprocess spawned
    called = {"n": 0}

    def rec(*a, **k):
        called["n"] += 1

    monkeypatch.setattr(notify.subprocess, "run", rec)
    notify.push(signal())
    assert called["n"] >= 1                                 # went through the seam, not the OS


def test_sig_push_degrades_when_toast_fails(monkeypatch):
    def boom(*a, **k):
        raise OSError("no GUI / headless")

    monkeypatch.setattr(notify.subprocess, "run", boom)
    assert notify.push(signal()) is None                    # logs + swallows, never raises
