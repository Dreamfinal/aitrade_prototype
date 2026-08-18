"""body/paper_broker.py — read-only market data off the live MT5 feed + a local paper ledger.

Track A venue decision (Rex 2026-07-20, task-6.md #1): paper trade OFF THE LIVE FEED, not
Standard-demo (contract spec mismatch, D-09/D-22) and not a synthetic tick generator (that
would prove nothing about real fills). PaperBroker wraps a real broker for tick()/symbol_info()
ONLY — read-only market data — and never calls send()/positions()/market_request() on it, so
this module cannot place a real order no matter what the caller does with it (NO REAL MONEY,
D-03). All position state lives in a local JSONL ledger this class owns.
"""
import json
import pathlib
from dataclasses import asdict, dataclass


@dataclass
class LedgerRow:
    ts: str
    symbol: str
    event: str          # "fill" | "exit" | "cancel"
    side: int
    entry: float | None
    sl: float | None
    target: float | None
    exit_price: float | None
    realized_R: float | None
    model_spread_usd: float
    observed_spread_usd: float | None
    risk_dollars: float | None
    pnl_dollars: float | None
    reason: str
    partialed: bool | None = None


class PaperBroker:
    """Wraps a real broker (MT5Broker) for tick()/symbol_info() only — read-only. `real_broker`
    can be a paper-safe stand-in in tests; it is never asked to send an order."""

    def __init__(self, real_broker, *, ledger_path):
        self._real = real_broker
        self.ledger_path = pathlib.Path(ledger_path)
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)

    def tick(self, symbol):
        """Live bid/ask — read-only passthrough. Never None-swallows: a dead feed must surface
        (the runner needs to know it can't observe fills, not silently skip a day)."""
        return self._real.tick(symbol)

    def symbol_info(self, symbol):
        return self._real.symbol_info(symbol)

    def observed_spread(self, symbol):
        """bid/ask spread right now, in $/oz (XAUUSDc digits=3, so ask-bid is already $/oz) —
        this is the number kill_criteria.py compares against the model ($0.24, D-18 p99 $0.26)."""
        t = self.tick(symbol)
        if not t:
            return None
        return round(t["ask"] - t["bid"], 6)

    def record(self, symbol, event, *, side=None, entry=None, sl=None, target=None,
              exit_price=None, realized_R=None, model_spread_usd=0.24, observed_spread_usd=None,
              risk_dollars=None, pnl_dollars=None, reason="", ts=None, partialed=None):
        """Append one ledger row (JSONL, append-only — task-6.md #7: log every signal+result)."""
        import datetime
        row = LedgerRow(
            ts=ts or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            symbol=symbol, event=event, side=side, entry=entry, sl=sl, target=target,
            exit_price=exit_price, realized_R=realized_R, model_spread_usd=model_spread_usd,
            observed_spread_usd=observed_spread_usd, risk_dollars=risk_dollars,
            pnl_dollars=pnl_dollars, reason=reason, partialed=partialed,
        )
        with self.ledger_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(row), ensure_ascii=False) + "\n")
        return row

    def read_ledger(self):
        """All rows so far, oldest first. Missing file -> [] (fresh runner, not an error)."""
        if not self.ledger_path.exists():
            return []
        with self.ledger_path.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
