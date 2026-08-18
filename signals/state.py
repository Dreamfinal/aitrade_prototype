"""signals/state.py — per-coin last-seen store for shift detection (P5_GATE §1.4).

Reuses output/cache.py (no new cache mechanism). Soft-fail like sentiment.read_cached:
missing/corrupt -> None, so the caller treats it as prev=None (first round). Pure: no
net/LLM (SV-1). State is one map {coin: last_seen} stored under config.SIGNAL_STATE.
"""
from pathlib import Path

import config
from output import cache


def _path(cache_dir):
    return config.SIGNAL_STATE if cache_dir is None else Path(cache_dir) / "signal_state.json"


def read(coin, *, cache_dir=None):
    """The coin's last-seen snapshot, or None if absent/corrupt."""
    entry = cache.read(_path(cache_dir))          # cache.read soft-fails to None
    if not entry:
        return None
    return (entry.get("payload") or {}).get(coin)


def write(coin, current, *, cache_dir=None):
    """Persist this coin's snapshot, leaving other coins untouched."""
    path = _path(cache_dir)
    entry = cache.read(path)
    seen = (entry.get("payload") or {}) if entry else {}
    seen[coin] = current
    cache.write(path, seen)
