"""30-day window + cap 3/author + normalize -> engagement_score.
Pure: inject `now`, no network, no real clock (ENG-6 deterministic)."""

WINDOW_DAYS = 30
CAP_PER_AUTHOR = 3
DAY = 86400.0


def score(items, now, window_days=WINDOW_DAYS, cap_per_author=CAP_PER_AUTHOR):
    cutoff = now - window_days * DAY
    in_window = [it for it in items if it.get("created_utc", 0) >= cutoff]  # ENG-1 (<= age, inclusive)
    kept = _cap_by_author(in_window, cap_per_author)                       # ENG-5 cap after window
    return [_with_score(it, now, window_days) for it in kept]


def _cap_by_author(items, cap):
    """Keep top-`cap` items per author by raw engagement; author=None is exempt (ENG-2/7)."""
    counts = {}
    out = []
    for it in sorted(items, key=lambda x: x.get("engagement", 0), reverse=True):
        author = it.get("author")
        if author is None:
            out.append(it)
            continue
        if counts.get(author, 0) < cap:
            counts[author] = counts.get(author, 0) + 1
            out.append(it)
    return out


def _with_score(it, now, window_days):
    """raw engagement weighted by recency (newer -> higher); monotonic in both (ENG-3)."""
    raw = it.get("engagement", 0)
    age_days = max(0.0, (now - it.get("created_utc", now)) / DAY)
    recency = max(0.0, 1.0 - age_days / window_days)
    out = dict(it)
    out["engagement_score"] = float(raw) * (0.5 + 0.5 * recency)
    return out
