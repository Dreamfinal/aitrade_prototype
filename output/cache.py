"""JSON cache + timestamp. Read-only on read (CA-5: never triggers fetch/LLM).
Atomic write via os.replace so a crash mid-write can't corrupt the live file.
"""
import json
import os
import time
from pathlib import Path


def write(path, payload, now=None):
    now = time.time() if now is None else now
    entry = {"ts": now, "payload": payload}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(entry, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)  # atomic on same volume
    return entry


def read(path):
    """Return the stored entry, or None if missing/corrupt (CA-4: soft fail)."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def age_minutes(entry, now=None):
    now = time.time() if now is None else now
    return (now - entry["ts"]) / 60.0


def is_stale(entry, ttl_min, now=None):
    return age_minutes(entry, now) > ttl_min


def demo():
    import tempfile
    p = Path(tempfile.mkdtemp()) / "c.json"
    write(p, {"x": 1}, now=1000)
    e = read(p)
    assert e["payload"] == {"x": 1}
    assert e["ts"] == 1000
    assert age_minutes(e, now=1000 + 120) == 2.0          # CA-2
    assert is_stale(e, ttl_min=1, now=1000 + 120)          # CA-3
    assert not is_stale(e, ttl_min=5, now=1000 + 120)
    p.write_text("{bad json")
    assert read(p) is None                                  # CA-4
    assert read(p.parent / "nope.json") is None
    print("cache demo OK")


if __name__ == "__main__":
    demo()
