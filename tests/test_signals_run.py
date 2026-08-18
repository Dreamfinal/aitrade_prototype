"""P5 ก้อน C — daily orchestration smoke. SIG-RUN-*.

run_daily ร้อย step: /ingest -> /analyze-all -> /deepdive -> evaluate -> push, แล้วเขียน
signal_state (P5_GATE §3). Smoke only: every collaborator is injected as a stub so the
test touches no net/LLM. Red until `signals/run.py::run_daily` exists.

Assumed run_daily contract (Dex confirm/adjust — see reply to Rey): collaborators are
keyword-injectable callables that default to the real ingest/analyze_all/deepdive +
state/cache/rules/notify on the production path:
    run_daily(coins, *, ingest, analyze_all, deepdive, load_current,
              read_state, write_state, evaluate, push, config) -> list[Signal]
"""
import urllib.request

from signals.run import run_daily
from tests._fixtures_signals import ALL_ON, signal, state


def _harness(signals_for=lambda coin: [signal(coin=coin)]):
    """Build a fully-stubbed collaborator set + a shared call log."""
    calls = []
    pushed, written = [], []

    def ingest():
        calls.append("ingest")

    def analyze_all():
        calls.append("analyze_all")

    def deepdive():
        calls.append("deepdive")

    def load_current(coin):
        calls.append(("load", coin))
        return state(price=110_000)

    def read_state(coin):
        calls.append(("read_state", coin))
        return None

    def write_state(coin, current):
        calls.append(("write_state", coin))
        written.append((coin, current))

    def evaluate(coin, current, prev, config):
        calls.append(("evaluate", coin))
        return signals_for(coin)

    def push(sig):
        calls.append(("push", sig["type"]))
        pushed.append(sig)

    seams = dict(ingest=ingest, analyze_all=analyze_all, deepdive=deepdive,
                 load_current=load_current, read_state=read_state,
                 write_state=write_state, evaluate=evaluate, push=push, config=ALL_ON)
    return calls, pushed, written, seams


def test_sig_run_pipeline_order():
    calls, _, _, seams = _harness()
    run_daily(["BTC"], **seams)
    # the three pipeline jobs run in the STATUS-frozen order, before any evaluation
    assert calls.index("ingest") < calls.index("analyze_all") < calls.index("deepdive")
    assert calls.index("deepdive") < calls.index(("evaluate", "BTC"))


def test_sig_run_signal_feeds_push():
    calls, pushed, _, seams = _harness()
    run_daily(["BTC"], **seams)
    assert [s["type"] for s in pushed] == ["price_level"]      # every fired signal pushed
    assert calls.index(("evaluate", "BTC")) < calls.index(("push", "price_level"))


def test_sig_run_writes_state_after_evaluate():
    calls, _, written, seams = _harness()
    run_daily(["BTC"], **seams)
    assert [c for c, _ in written] == ["BTC"]                  # last-seen persisted
    assert calls.index(("evaluate", "BTC")) < calls.index(("write_state", "BTC"))


def test_sig_run_no_signal_no_push():
    calls, pushed, written, seams = _harness(signals_for=lambda coin: [])
    run_daily(["BTC"], **seams)
    assert pushed == []                                        # nothing fired -> nothing pushed
    assert [c for c, _ in written] == ["BTC"]                  # but state still advances


def test_sig_run_is_net_free(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("net in run_daily!")))
    _, _, _, seams = _harness()
    run_daily(["BTC", "ETH"], **seams)                         # stubs only -> no network


def test_sig_run_returns_fired_signals():
    _, pushed, _, seams = _harness()
    out = run_daily(["BTC"], **seams)
    assert out == pushed                                       # returns what it pushed
