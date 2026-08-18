"""signals/run.py — daily orchestration (P5_GATE §3, ก้อน C).

Strings the pipeline: ingest -> analyze_all -> deepdive (once), then per coin
load_current -> read_state -> evaluate -> push(each fired) -> write_state. Every
collaborator is a keyword seam defaulting to the real production callable, so the smoke
test injects stubs and touches no net/LLM. Returns the list of pushed signals.

Production defaults are the cron path (owner/Rex verify the live toast + schtasks);
the test suite overrides all seams, so they are never exercised under pytest.
"""
from signals import feed, notify, rules, state

DEFAULT_CONFIG = {"triggers": "all", "confidence_min": 0.5}


def _default_ingest():
    from server import INGEST
    INGEST()


def _default_analyze_all():
    from config import WATCHLIST
    from server import _run_job
    for coin in WATCHLIST:
        _run_job(coin)


def _default_deepdive():
    from server import DEEPDIVE
    DEEPDIVE()


def _default_load_current(coin):
    """Flatten the analyse + sentiment caches into the flat dict evaluate consumes
    (P5_GATE interface #1: flattening is orchestration's job, not evaluate's)."""
    from config import CACHE_DIR
    from output import cache
    from analysis import sentiment
    entry = cache.read(CACHE_DIR / f"{coin}.json")
    r = entry["payload"] if entry else {}
    ind = r.get("indicators") or {}
    sent = (sentiment.read_cached(cache_dir=CACHE_DIR) or {}).get(coin) or {}
    return {"price": ind.get("price"), "entry": r.get("entry"),
            "target": r.get("target"), "stop_loss": r.get("stop_loss"),
            "confidence": r.get("confidence"), "label": sent.get("label"),
            "situation": (r.get("ta_full") or {}).get("situation")}


def run_daily(coins, *, ingest=_default_ingest, analyze_all=_default_analyze_all,
              deepdive=_default_deepdive, load_current=_default_load_current,
              read_state=None, write_state=None, evaluate=rules.evaluate,
              push=notify.push, append_feed=feed.append_feed, config=None):
    if read_state is None:
        read_state = lambda coin: state.read(coin)
    if write_state is None:
        write_state = lambda coin, current: state.write(coin, current)
    if config is None:
        config = DEFAULT_CONFIG

    ingest()
    analyze_all()
    deepdive()

    fired = []
    for coin in coins:
        current = load_current(coin)
        prev = read_state(coin)
        for sig in evaluate(coin, current, prev, config):
            push(sig)
            fired.append(sig)
        write_state(coin, current)      # advance last-seen even when nothing fired
    append_feed(fired)                  # one batch into the in-page feed (even if [])
    return fired
