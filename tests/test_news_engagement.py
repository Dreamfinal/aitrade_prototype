"""P2.3 — news/engagement.py — ENG-1..ENG-7 (pure, inject now)."""
from news.engagement import score
from tests._fixtures_news import DAY, NOW


def _item(id_, author, off_days, eng):
    return {"id": id_, "author": author, "created_utc": NOW - off_days * DAY,
            "engagement": eng, "coins": [], "url": "u", "snippet": ""}


def test_eng1_window_drops_old_keeps_boundary_inclusive():
    items = [_item("a", "x", 10, 5), _item("b", "x", 40, 5),
             _item("c", "x", 30, 5)]          # exactly 30 days -> kept (<=)
    out_ids = {it["id"] for it in score(items, now=NOW, window_days=30)}
    assert out_ids == {"a", "c"}


def test_eng2_cap_three_per_author_keeps_top_engagement():
    items = [_item(f"a{i}", "spammer", 1, eng) for i, eng in enumerate([1, 9, 5, 8, 2])]
    out = score(items, now=NOW)
    assert len(out) == 3
    kept = sorted(it["engagement"] for it in out)
    assert kept == [5, 8, 9]                   # the three highest


def test_eng3_score_monotonic_in_raw_and_recency():
    a = _item("a", "x", 1, 100)
    b = _item("b", "y", 1, 50)                  # same age, lower raw
    sa, sb = score([a, b], now=NOW)
    smap = {it["id"]: it["engagement_score"] for it in (sa, sb)}
    assert smap["a"] >= smap["b"]              # higher raw -> not-lower score
    new = _item("n", "x", 1, 50)
    old = _item("o", "y", 20, 50)              # same raw, older
    out = {it["id"]: it["engagement_score"] for it in score([new, old], now=NOW)}
    assert out["n"] >= out["o"]               # newer -> not-lower score


def test_eng4_empty_in_empty_out():
    assert score([], now=NOW) == []


def test_eng5_cap_counted_after_window():
    # 3 in-window + 2 out-of-window for same author: in-window ones must survive
    items = ([_item(f"in{i}", "x", 1, 100) for i in range(3)]
             + [_item(f"old{i}", "x", 40, 999) for i in range(2)])
    out = score(items, now=NOW, window_days=30)
    assert {it["id"] for it in out} == {"in0", "in1", "in2"}


def test_eng6_deterministic():
    items = [_item("a", "x", 1, 10), _item("b", "y", 2, 20)]
    assert score(items, now=NOW) == score(items, now=NOW)


def test_eng7_author_none_exempt_from_cap():
    items = [_item(f"n{i}", None, 1, i) for i in range(5)]   # 5 anon items
    out = score(items, now=NOW)
    assert len(out) == 5                       # None is NOT collapsed into one author
