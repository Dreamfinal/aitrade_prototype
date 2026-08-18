"""signals/feed.py — in-page notification feed (SIG-FEED-*, SV-1).

Pure render-side store: stamp each fired signal with `ts`, prepend newest-first,
cap to the latest 50, persist through output.cache's {ts,payload} envelope. Read
soft-fails to [] (missing/corrupt) — mirrors analysis.sentiment.read_cached. No
net, no LLM: imports stay output.cache / time / config only (SV-1).
"""
import time

from config import CACHE_DIR
from output import cache

FEED_PATH = CACHE_DIR / "signal_feed.json"


def append_feed(signals, *, now=None, cap=50, path=FEED_PATH):
    """Stamp each signal with `ts`, prepend (newest-first) onto the stored feed,
    cap to the newest `cap`, persist, return the new feed. Empty `signals` keeps
    the existing feed unchanged."""
    now = time.time() if now is None else now
    stamped = [{**sig, "ts": now} for sig in signals]
    feed = (stamped + read_feed(path=path))[:cap]
    cache.write(path, feed)
    return feed


def read_feed(*, path=FEED_PATH):
    """Stored feed list, or [] if missing/corrupt (soft-fail, never throws)."""
    entry = cache.read(path)
    return entry["payload"] if entry else []


def demo():
    import tempfile
    p = Path(tempfile.mkdtemp()) / "f.json"
    append_feed([{"coin": "OLD"}], now=1, path=p)
    feed = append_feed([{"coin": "NEW"}], now=2, path=p)
    assert feed[0]["coin"] == "NEW" and feed[-1]["coin"] == "OLD"   # newest-first
    assert read_feed(path=p)[0]["coin"] == "NEW"                    # persisted order
    assert append_feed([], now=3, path=p) == feed                  # empty keeps existing
    assert read_feed(path=p / "nope") == []                        # soft-fail
    print("feed demo OK")


if __name__ == "__main__":
    from pathlib import Path
    demo()
