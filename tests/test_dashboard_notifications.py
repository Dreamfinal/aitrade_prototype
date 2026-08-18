"""P5.1 — /report 'การแจ้งเตือน' section, rendered server-side from the feed.
DB-NOTIF-* + SV-1 render-path purity.

render_dashboard(..., notifications=...):
  None -> no section at all (back-compat: page byte-identical, the 283 stay green)
  []   -> empty section with an honest "ยังไม่มีการแจ้งเตือน" (never crashes)
  [..] -> one row per signal: coin · ชนิดไทย · message_th · เวลา(จาก ts) · disclaimer
Red until render_dashboard grows the `notifications` param (TypeError on the kwarg today).
"""
import ast
import time
from pathlib import Path

import config
from config import DISCLAIMER
from output.dashboard import render_dashboard


def _notif(coin="BTC", type="price_level",
           message_th="BTC แตะระดับราคาเป้าหมาย 108000", ts=1_700_000_000.0):
    """A stamped signal as it sits in the feed (signal dict + `ts`)."""
    return {"coin": coin, "type": type, "message_th": message_th,
            "numbers": {"price": 110_000, "target": 108_000},
            "confidence": 0.8, "disclaimer": DISCLAIMER, "ts": ts}


def _section(html):
    return html[html.index('class="notifications"'):]


# ── back-compat: None == omitted, no section ─────────────────────────────────
def test_notif_none_keeps_page_byte_identical():
    now = time.time()
    reports = {"BTC": None}
    base = render_dashboard(reports, now=now)
    explicit = render_dashboard(reports, now=now, notifications=None)
    assert explicit == base                         # default None == omitting it
    assert "การแจ้งเตือน" not in explicit            # no section rendered at all


# ── empty feed: section present, honest empty state, no crash ────────────────
def test_notif_empty_renders_empty_section():
    html = render_dashboard({"BTC": None}, now=time.time(), notifications=[])
    assert 'class="notifications"' in html
    assert "การแจ้งเตือน" in html                   # the <h2> heading
    assert "ยังไม่มีการแจ้งเตือน" in html            # honest empty state


# ── populated: each row carries coin · ชนิดไทย · message · disclaimer ────────
def test_notif_row_has_coin_message_disclaimer():
    html = render_dashboard(
        {"BTC": None}, now=time.time(),
        notifications=[_notif(coin="ETH", message_th="ETH หลุดแนวตัดขาดทุน 96000")])
    sec = _section(html)
    assert "ETH" in sec                             # coin
    assert "ETH หลุดแนวตัดขาดทุน 96000" in sec       # message_th shown verbatim
    assert DISCLAIMER in html                        # disclaimer carried (honesty rule)


def test_notif_time_is_formatted_not_raw_epoch():
    html = render_dashboard({"BTC": None}, now=time.time(),
                            notifications=[_notif(ts=1_700_000_000.0)])
    sec = _section(html)
    assert "1700000000" not in sec                  # ts is formatted, not dumped raw


def test_notif_one_row_per_signal():
    notifs = [_notif(coin="BTC"), _notif(coin="ETH"), _notif(coin="SOL")]
    html = render_dashboard({"BTC": None}, now=time.time(), notifications=notifs)
    sec = _section(html)
    assert all(c in sec for c in ("BTC", "ETH", "SOL"))
    assert "ยังไม่มีการแจ้งเตือน" not in sec          # non-empty -> no empty-state text


# ── SV-1 extension: the render path stays LLM-free + net-free (AST) ──────────
FORBIDDEN_IMPORTS = ("requests", "urllib", "http.client", "socket", "analysis.llm")


def test_sv1_dashboard_render_path_never_imports_net_or_llm():
    f = Path(config.__file__).parent / "output" / "dashboard.py"
    tree = ast.parse(f.read_text(encoding="utf-8"))
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module)
    bad = [m for m in mods for p in FORBIDDEN_IMPORTS
           if m == p or m.startswith(p + ".")]
    assert not bad, f"dashboard.py imports {bad} — render path must stay pure (SV-1)"
