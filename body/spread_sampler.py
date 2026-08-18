"""body/spread_sampler.py — task-11 item 4 (D-36): standalone XAUUSDc tick-spread logger.

D-18 only measured spread inside the 13:30-14:00Z NY entry window; task-10 Stage 3's cost model
needs real spread data outside that window too (vityayut 2 may enter at other hours). Sample
continuously so the data has lead time before Stage 3 needs it.

Standalone new file — does NOT touch body/paper_runner.py (task-11 boundary). Call it as its own
extra line in run_paper_trade.ps1, right after the paper_runner cycle, so it rides the same
15-minute cadence without coupling to the scheduler's own logic.

MT5-disconnected (or any failure): write ONE error row and return None, never raise — a broken
sampler must not break the paper_runner pipe it rides alongside (same "never crash the scheduler"
discipline as paper_runner._raise_pipe_break_flag)."""
import csv
import pathlib
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "reports" / "paper" / "spread_samples.csv"
SYMBOL = "XAUUSDc"
_FIELDS = ["ts", "bid", "ask", "spread_usd", "error"]


def _now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _append_row(row, path):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=_FIELDS)
        if is_new:
            w.writeheader()
        w.writerow({**{k: "" for k in _FIELDS}, **row})


def sample_once(symbol=SYMBOL, path=OUT_PATH, now_iso=None, mt5=None):
    """1 เรียก = 1 tick -> 1 แถว CSV. mt5=None -> lazy-connect ของจริง (MetaTrader5 + ensure_connected);
    inject mt5 ปลอมในเทสต์ ข้ามการต่อจริงไปเลย (pattern เดียวกับ body.broker.MT5Broker).
    ต่อ/อ่าน tick ไม่ได้ -> เขียนแถว error 1 แถวแล้ว return None (ไม่ raise — ต้องไม่ทำท่อ scheduler พัง)."""
    now_iso = now_iso or _now_iso()
    try:
        if mt5 is None:
            from data_provider.mt5_provider import ensure_connected
            import MetaTrader5 as mt5
            ensure_connected()
        mt5.symbol_select(symbol, True)
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            raise RuntimeError("no tick")
        row = {"ts": now_iso, "bid": float(tick.bid), "ask": float(tick.ask),
               "spread_usd": float(tick.ask - tick.bid)}
        _append_row(row, path)
        return row
    except Exception as e:
        _append_row({"ts": now_iso, "error": str(e)}, path)
        return None


if __name__ == "__main__":
    print(sample_once())
