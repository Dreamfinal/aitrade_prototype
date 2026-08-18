"""§8 dashboard — DB-1..DB-8 (HTML render assertions)."""
import time

from config import DISCLAIMER
from output.dashboard import render_dashboard


def _report(now):
    return {
        "coin": "BTC", "verdict": "trade", "entry": 100_000, "target": 108_000,
        "stop_loss": 96_000, "RR": 2.0, "confidence": 0.7,
        "commentary": "แนวโน้มขึ้น", "disclaimer": DISCLAIMER, "ts": now - 120,
    }


def test_db1_renders_n_rows():
    now = time.time()
    reports = {c: None for c in ["BTC", "ETH", "SOL"]}
    html = render_dashboard(reports, now=now)
    assert html.count('class="coin-row"') == 3        # P7.3: light list row per coin


def test_db2_entry_target_sl_in_baht_plus_rr():
    now = time.time()
    html = render_dashboard({"BTC": _report(now)}, now=now)
    assert "96,000" in html and "108,000" in html and "100,000" in html
    assert "RR" in html and ": 2.0" in html   # ? help bubble sits between label and value


def test_db_wait_verdict_shows_pending_not_baht_dash():
    """verdict 'รอ' -> target/SL/RR = null -> 'รอสัญญาณ' ข้อความชัด ไม่ใช่ '฿—' เปล่า (owner feedback)."""
    now = time.time()
    r = dict(_report(now), verdict="รอ", target=None, stop_loss=None, RR=None)
    html = render_dashboard({"BTC": r}, now=now)
    assert "รอสัญญาณ" in html
    assert "฿—" not in html


def test_db_help_bubbles_explain_jargon():
    """ศัพท์ (RR ฯลฯ) มีไอคอน ? + tooltip อธิบาย (owner: มือใหม่จะได้ไม่ต้องถามซ้ำ)."""
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    assert 'class="help"' in html and 'title="Risk:Reward' in html


def test_db_notifications_dedup_caps_spam():
    """signal ซ้ำ ๆ (กดวิเคราะห์หลายรอบ) -> dedup เหลือ 1 แถว (owner: การแจ้งเตือนยาวเหยียด)."""
    now = time.time()
    one = {"coin": "BTC", "type": "price_level", "message_th": "BTC แตะเป้า",
           "ts": now, "disclaimer": "ข้อความ"}
    html = render_dashboard({"BTC": None}, now=now, notifications=[one] * 5)
    assert html.count('class="notif"') == 1


def test_db3_shows_last_updated():
    now = time.time()
    html = render_dashboard({"BTC": _report(now)}, now=now)
    assert "ล่าสุด 2 นาที" in html


def test_db4_five_model_selector():
    html = render_dashboard({"BTC": None}, now=time.time())
    for name in ("qwen2.5:7b", "qwen3:8b", "llama3.1:8b",
                 "typhoon2.5-qwen3-4b", "typhoon2.1-gemma3-12b"):
        assert name in html


def test_db5_auto_hand_button_disabled():
    html = render_dashboard({"BTC": None}, now=time.time())
    assert "auto-hand" in html
    btn = html[html.index("auto-hand"):]
    assert "disabled" in btn[:80]


def test_db6_crypto_active_others_coming_soon():
    html = render_dashboard({"BTC": None}, now=time.time())
    assert '<option value="crypto">' in html
    assert "coming soon" in html


def test_db7_disclaimer_visible():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    assert "ไม่ใช่คำแนะนำการลงทุน" in html


def test_db8_unanalyzed_card_not_error():
    html = render_dashboard({"BTC": None}, now=time.time())
    assert "ยังไม่วิเคราะห์" in html


# ---- DB-9: interactivity is wired, not dead HTML (root cause of the Phase-1 bug:
# tests checked HTML structure but never that the buttons call the backend). ----
def test_db9_page_carries_a_script():
    html = render_dashboard({"BTC": None}, now=time.time())
    assert "<script>" in html                       # not static HTML


def test_db9_analyze_buttons_present_and_targeted():
    html = render_dashboard({"BTC": None, "ETH": None}, now=time.time())
    assert 'class="analyze" data-coin="BTC"' in html  # per-coin button knows its coin
    assert 'class="analyze" data-coin="ETH"' in html
    assert 'class="analyze-all"' in html              # board-wide button exists


def test_db9_js_hits_endpoints_with_engine_and_polls():
    html = render_dashboard({"BTC": None}, now=time.time())
    assert "/analyze/" in html and "/analyze-all" in html
    assert "/jobs/" in html                            # polls job state
    assert "engineVal()" in html and "engine=" in html  # engine param sent


def test_db9_js_sends_model_param_too():
    html = render_dashboard({"BTC": None}, now=time.time())
    assert "modelVal()" in html and "&model=" in html
    # both endpoints (analyze + analyze-all) carry the model
    assert html.count("encodeURIComponent(modelVal())") >= 2


def test_db9_css_inlined_into_head(monkeypatch):
    from output import dashboard
    monkeypatch.setattr(dashboard, "_CSS", ".card{border:2px solid red}")
    html = dashboard.render_dashboard({"BTC": None}, now=time.time())
    head = html[: html.index("</head>")]
    assert "<style>" in head and ".card{border:2px solid red}" in head


def test_db9_render_ok_when_css_file_missing(monkeypatch):
    from output import dashboard
    monkeypatch.setattr(dashboard, "_CSS", "")        # file not shipped yet
    html = dashboard.render_dashboard({"BTC": None}, now=time.time())
    head = html[: html.index("</head>")]
    assert "<style></style>" in head                  # mechanism present, no crash


# ---- DB-10 (P7.1 -> P7.3 UX overhaul): the chart is WIRED, not a dead div (same root-cause
# guard as DB-9: assert it actually fetches candles+overlay and loads the charting lib). P7.3
# overhaul: the chart lives in the per-coin modal detail (one container per coin), opened on
# row-click; the lazy click-to-view button stays gone. ----
def test_db10_coin_has_chart_box_in_detail():
    now = time.time()
    html = render_dashboard({"BTC": _report(now)}, now=now)
    assert 'class="chart-box" data-coin="BTC"' in html     # chart container per coin (in modal detail)
    assert 'class="show-chart"' not in html                # lazy click-to-view button gone (P7.3)


def test_db_p73_every_coin_has_chart_box():
    html = render_dashboard({"BTC": None, "ETH": _report(time.time())}, now=time.time())
    assert html.count('class="chart-box"') == 2            # one chart per coin, analyzed or not
    assert 'class="show-chart"' not in html                # no lazy button anywhere


# ---- P7.3 UX overhaul: light list + modal + Thai timeframe + sparkline + honest tech slot ----
def test_db_p73_rows_are_light_no_heavy_controls():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    start = html.index('class="coin-row"')
    row = html[start:html.index('</button>', start)]      # the row's own closing tag, not the header button's
    assert 'data-coin="BTC"' in row and 'verdict-badge' in row and 'class="spark"' in row
    assert 'tf-select' not in row and 'class="analyze"' not in row   # heavy controls live in the modal, not the row


def test_db_p73_modal_present_and_closable():
    html = render_dashboard({"BTC": None}, now=time.time())
    assert 'class="modal-overlay"' in html and 'class="modal-body"' in html
    assert 'class="modal-close"' in html                   # explicit close button
    assert "_closeModal" in html and "Escape" in html      # click-outside/Esc wired


def test_db_p73_timeframe_labels_thai_not_raw_codes():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    for label in ("รายวัน", "4 ชม.", "1 ชม.", "15 นาที", "5 นาที", "1 นาที"):
        assert label in html                               # human Thai shown to the user
    assert '<option value="1D"' in html and '<option value="240"' in html  # raw res code is the value, not the visible text


def test_db_p73_sparkline_wired_from_ohlcv():
    html = render_dashboard({"BTC": None}, now=time.time())
    assert "_spark" in html and "polyline" in html         # inline SVG sparkline (no charting lib)
    assert "fetch('/ohlcv/'+row.dataset.coin" in html      # filled from the existing candle feed


def test_db_p73_technique_slot_is_honest_placeholder():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    assert 'class="tech-slot"' in html                     # layout slot exists (item 5)
    assert "กำลังจัดเตรียมคำแนะนำเทคนิค" in html            # honest pending text (server-side default + JS empty fallback)


# ---- P7.3 item 5: technique panel is WIRED to /techniques, not a dead slot (same root-cause
# guard as DB-9/DB-10: assert the JS actually fetches the endpoint and renders ranked + avoid). ----
def test_db_p73_technique_panel_wired_to_endpoint():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    assert "fetch('/techniques/'" in html                  # JS hits the real endpoint (not a dead slot)
    assert "_loadTech" in html and "_renderTech" in html   # load + render wired
    assert "d.ranked" in html and ".tech-rank" in html     # ranked list rendered (numbered)
    assert "tech-avoid" in html and "ห้ามใช้" in html       # avoid list rendered (red 'do not use')


def test_db_p73_technique_no_hardcoded_techniques_server_side():
    # all technique content comes from /techniques — the rendered page must not bake in a ranked
    # <ol> server-side (only the honest-pending slot ships in the static markup; JS fills the rest).
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    slot_start = html.index('class="tech-slot"')
    slot = html[slot_start:html.index("</div>", slot_start)]
    assert "tech-ranked" not in slot                       # no server-rendered ranked list
    assert "tech-pending" in slot                          # honest pending only, until JS loads


def test_db_p73_technique_fetch_cleaned_up_on_close():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    assert "_techAbort" in html and ".abort()" in html     # in-flight techniques fetch cancelled on modal close
    assert "_closeModal" in html


def test_db_p73_technique_items_are_clickable_info_only():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    assert "tech-item" in html and "classList.toggle('open')" in html  # click reveals note/indicators
    assert "tech-note" in html and "tech-ind" in html      # the detail it reveals
    # info-only panel: the tech-item click handler toggles a class and returns — never touches the chart
    handler = html[html.index("e.target.closest('.tech-item')"):]
    handler = handler[: handler.index("\n")]
    assert "toggle('open')" in handler and "_load" not in handler and "_startCard" not in handler


def test_db_p73_markers_capped_not_one_per_bar():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    assert "_MAX_MARKERS" in html and "slice(-_MAX_MARKERS)" in html  # only the latest few markers drawn


def test_db_p73_auto_refresh_loop_wired():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    assert "setInterval" in html                           # auto-refresh loop exists
    assert "_REFRESH=30" in html                           # 30s cadence (not some other interval)
    assert "fetch('/ohlcv/'" in html                       # the loop re-fetches candles


def test_db_p73_countdown_element_present():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    assert 'class="countdown"' in html                     # visible per-card countdown
    assert "อัปเดตใน" in html                              # human-readable label


def test_db_p73_refresh_updates_data_not_llm():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    # the refresh path (_load) re-fetches the three DATA endpoints; analysis stays on the manual button
    assert "fetch('/markers/'" in html and "fetch('/overlay/'" in html
    chart_script = html[html.index("_REFRESH"):]          # chart/refresh block only (manual /analyze buttons live earlier)
    assert "/analyze" not in chart_script                 # no LLM trigger inside the refresh loop


def test_db10_chart_js_fetches_candles_and_overlay():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    assert "fetch('/ohlcv/'" in html                       # lazy candle feed
    assert "fetch('/overlay/'" in html                     # lazy analysis overlay
    assert "?limit=200" in html                            # ~200 candles, not unbounded


def test_db10_chart_loads_vendored_lib_offline_and_draws():
    html = render_dashboard({"BTC": _report(time.time())}, now=time.time())
    assert "/vendor/lightweight-charts.js" in html         # self-hosted lib (offline, no CDN)
    assert "createChart" in html and "addCandlestickSeries" in html
    # null levels (verdict 'รอ') must be skipped, not drawn at 0
    assert "price!=null" in html and "createPriceLine" in html
