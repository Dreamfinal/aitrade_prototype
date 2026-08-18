"""dashboard.py — render the report dict into an HTML string.

Honest by construction: every page carries the disclaimer + a confidence bar and
says "แนะนำ" (never "การันตี"). The "อัตโนมือ" button is present but disabled
(INV-4 / DB-5) and crypto is the only active market (DB-6).

P7.3 UX overhaul: the page is a light LIST (coin + verdict badge + price + tiny
sparkline per row). Clicking a row opens a MODAL with the big chart + overlay +
Thai-language timeframe + 30s auto-refresh — one chart at a time, so nothing folds.
"""
import html
import pathlib
import re
import time

from config import DISCLAIMER, ENGINE_LABELS, ENGINES, MODEL_LABELS, MODELS

# Sara owns dashboard.css; we only inline it. Guard the file-missing case so render
# never breaks before she ships it (read once at import; tests monkeypatch _CSS).
_CSS_PATH = pathlib.Path(__file__).parent / "dashboard.css"
_CSS = _CSS_PATH.read_text(encoding="utf-8") if _CSS_PATH.exists() else ""

_MARKETS = [("crypto", "คริปโต", True), ("stock", "หุ้น", False), ("forex", "Forex", False)]


def _baht(v):
    return "—" if v is None else f"{v:,.0f}"


def _md_lite(text):
    """commentary จาก LLM อ่านยาก (owner: markdown ดิบ ** + เลขทศนิยมยาวเหยียด). render-side:
    escape -> ปัดเลขทศนิยมรกให้สั้น -> **bold** เป็น <strong> -> ขึ้นบรรทัดก่อนหัวข้อรายการ '1. 2. 3.'."""
    t = html.escape(str(text or ""))
    t = re.sub(r"\d+\.\d{3,}", lambda m: f"{float(m.group()):,.2f}", t)   # 4.373455... -> 4.37
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)               # **x** -> bold (escaped already, safe)
    t = re.sub(r"\s+(?=\d+\.\s*<strong>)", "<br>", t)                     # แตกบรรทัดก่อน 'N. <หัวข้อหนา>'
    return t


def _model_selector():
    opts = "".join(
        f'<option value="{html.escape(m)}">{html.escape(MODEL_LABELS[m])}</option>'
        for m in MODELS
    )
    return f'<select class="ab-model" name="model">{opts}</select>'


def _engine_selector():
    opts = "".join(
        f'<option value="{html.escape(e)}">{html.escape(ENGINE_LABELS[e])}</option>'
        for e in ENGINES
    )
    return f'<select class="ab-engine" name="engine">{opts}</select>'


def _market_selector():
    opts = ""
    for key, label, active in _MARKETS:
        if active:
            opts += f'<option value="{key}">{label}</option>'
        else:
            opts += f'<option value="{key}" disabled>{label} (coming soon)</option>'
    return f'<select class="market">{opts}</select>'


def _sentiment_block(card):
    """SENT-DB: honest sentiment strip. no_news state says so; never fabricates."""
    if card is None:
        return ""
    if card.get("state") == "no_news":
        return '<div class="sentiment empty">ยังไม่มีข่าว</div>'
    links = "".join(
        f'<a href="{html.escape(u)}" rel="noopener">ที่มา</a>' for u in card.get("sources", [])
    )
    return (
        f'<div class="sentiment" data-label="{html.escape(str(card.get("label","")))}">'
        f'<span class="label">{html.escape(str(card.get("label","")))}</span> '
        f'<span class="count">({card.get("count", 0)} ข่าว)</span>'
        f'<p class="reason">{html.escape(str(card.get("reason","")))}</p>'
        f'<div class="sources">{links}</div></div>'
    )


def _deepdive_block(card):
    """DD-DB: expandable deep-dive, rendered from cache (LLM-free). Native <details>
    needs no JS to toggle (ponytail). state != "ok" -> honest "ไม่พร้อม", never breaks."""
    if card is None:
        return ""
    if card.get("state") != "ok":
        return (
            '<details class="deepdive"><summary>วิเคราะห์เชิงลึก</summary>'
            '<p class="empty">วิเคราะห์เชิงลึกไม่พร้อม</p></details>'
        )
    data = card.get("data_section") or {}
    concept = card.get("concept_section") or {}
    refs = card.get("ta_refs") or {}
    conf = html.escape(str(card.get("confidence") or ""))
    stance = html.escape(str(card.get("stance") or ""))
    drivers = "".join(f"<li>{html.escape(str(d))}</li>" for d in concept.get("drivers", []))
    techniques = ", ".join(html.escape(str(t)) for t in refs.get("techniques", []))
    sources = "".join(
        f'<a href="{html.escape(u)}" rel="noopener">ที่มา</a>' for u in card.get("sources", [])
    )
    return (
        '<details class="deepdive"><summary>วิเคราะห์เชิงลึก</summary>'
        f'<section class="dd-data"><h4>ข้อมูล (Data)</h4>'
        f'<p>{html.escape(str(data.get("summary", "")))}</p></section>'
        f'<section class="dd-concept"><h4>แนวคิด (Concept)</h4>'
        f'<ul>{drivers}</ul><p>{html.escape(str(concept.get("narrative", "")))}</p></section>'
        f'<section class="dd-thesis"><h4>บทสรุป (Thesis)</h4>'
        f'<p class="stance" data-stance="{stance}">จุดยืน: {stance} (คำแนะนำ ไม่รับประกันผล)</p>'
        f'<p>{html.escape(str(card.get("reasoning_th", "")))}</p></section>'
        f'<div class="dd-trace"><span class="ta-situation">สภาพ: '
        f'{html.escape(str(refs.get("situation") or "—"))}</span>'
        f'<span class="ta-techniques">เทคนิค: {techniques or "—"}</span>'
        f'<div class="sources">{sources}</div></div>'
        f'<div class="confidence" data-conf="{conf}">ความเชื่อมั่น: {conf or "—"}</div>'
        f'<p class="disclaimer">{html.escape(str(card.get("disclaimer", "")))}</p>'
        '</details>'
    )


# type -> ชนิดไทย for the in-page notification feed (mirrors signals/rules.TYPES).
_NOTIF_TYPE_TH = {
    "price_level": "ราคาแตะระดับ",
    "sentiment_flip": "อารมณ์ตลาดพลิก",
    "ta_situation_change": "สภาพ TA เปลี่ยน",
    "confidence_threshold": "ความเชื่อมั่นข้ามเกณฑ์",
}


_NOTIF_SHOW = 8   # ponytail: cap visible rows; the rest collapse into "…and N more"


def _notif_row(n):
    # message_th already contains coin + action ("BTC แตะระดับราคาเป้าหมาย") -> no separate
    # coin/type spans (they double the words). No per-row disclaimer either (one in the footer).
    coin = html.escape(str(n.get("coin", "")))
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(n.get("ts")))   # never raw epoch
    return (
        f'<div class="notif" data-coin="{coin}">'
        f'<span class="msg">{html.escape(str(n.get("message_th", "")))}</span> '
        f'<time>{when}</time></div>'
    )


def _notifications_block(notifications):
    """DB-NOTIF: None -> no section (back-compat); [] -> honest empty. Render-side only (SV-1).
    Dedup repeated signals (same coin/type/message), newest first, cap to _NOTIF_SHOW rows."""
    if notifications is None:
        return ""
    if not notifications:
        return ('<section class="notifications"><h2>การแจ้งเตือน</h2>'
                '<p class="empty">ยังไม่มีการแจ้งเตือน</p></section>')
    seen = {}   # (coin,type,message) -> latest entry, kills the duplicate spam
    for n in notifications:
        k = (n.get("coin"), n.get("type"), n.get("message_th"))
        if k not in seen or (n.get("ts") or 0) > (seen[k].get("ts") or 0):
            seen[k] = n
    uniq = sorted(seen.values(), key=lambda x: x.get("ts") or 0, reverse=True)
    rows = "".join(_notif_row(n) for n in uniq[:_NOTIF_SHOW])
    more = (f'<p class="notif-more">…และอีก {len(uniq) - _NOTIF_SHOW} รายการ</p>'
            if len(uniq) > _NOTIF_SHOW else "")
    return f'<section class="notifications"><h2>การแจ้งเตือน</h2>{rows}{more}</section>'


# DB-PORT: ยอดกระเป๋า + กำไร/ขาดทุนเทียบ "ทุนตั้งต้น" (baseline = ยอดวันแรกที่บันทึก).
# ตัวเลขมาจาก Bitkub get_balances (read-only) × ราคาสด — render-side ไม่แต่งเลข/ไม่คิดสัญญาณ (INV-3/5).
# action-first: เปอร์เซ็นต์โต/ขาดทุนเป็นพระเอกตัวใหญ่ เขียวขึ้น/แดงลง; honest: ไม่มี baseline -> บอกตรง ๆ.
_PORTFOLIO_STYLE = """<style>
.portfolio{width:min(100% - 2rem,60rem);margin:1rem auto 0;padding:1rem 1.2rem;border:1px solid var(--line,#cbd6db);
  border-radius:12px;background:var(--surface-raised,#fff);box-shadow:var(--shadow,0 6px 18px rgba(30,51,62,.06))}
.portfolio h2{margin:0 0 .5rem;font-size:1rem;color:var(--ink,#17262f)}
.pf-hero{font-size:1.9rem;font-weight:900;letter-spacing:.01em;line-height:1.1}
.pf-hero.pending{font-size:1.05rem;font-weight:700;color:var(--muted,#687b84)}
.pf-pnl{font-size:1rem;font-weight:700;opacity:.85}
.pf-stats{display:flex;flex-wrap:wrap;gap:.4rem 1.6rem;margin:.6rem 0 .2rem;font-size:.9rem;color:var(--ink-soft,#425761)}
.pf-stats b{color:var(--ink,#17262f);font-variant-numeric:tabular-nums}
.pf-holds{list-style:none;margin:.5rem 0 0;padding:.5rem 0 0;border-top:1px solid var(--line,#eef2f4)}
.pf-holds li{display:grid;grid-template-columns:5rem 1fr auto;gap:.5rem;padding:.18rem 0;font-size:.88rem;
  color:var(--ink-soft,#425761);font-variant-numeric:tabular-nums}
.pf-holds .pf-coin{font-weight:700;color:var(--ink,#17262f)}
</style>"""


def _portfolio_block(pf):
    """pf: dict {total_thb, baseline_thb, cash_thb, holdings:[{coin,amount,value_thb}], ts} | None.
    None -> ไม่แสดง (back-compat). pnl = total - baseline; pct = pnl/baseline*100 (baseline 0/None
    -> honest 'ยังไม่ได้ตั้งทุนตั้งต้น', ไม่หารศูนย์)."""
    if pf is None:
        return ""
    total, base = pf.get("total_thb"), pf.get("baseline_thb")
    if total is not None and base:
        pnl = total - base
        pct = pnl / base * 100
        up = pnl >= 0
        color = "var(--trade,#15a34a)" if up else "var(--danger,#dc2626)"
        arrow, sign = ("▲", "+") if up else ("▼", "")
        word = "พอร์ตโต" if up else "พอร์ตขาดทุน"
        hero = (f'<div class="pf-hero" style="color:{color}">{arrow} {sign}{pct:,.2f}% '
                f'<span class="pf-pnl">({word} {sign}฿{pnl:,.0f})</span></div>')
    else:
        hero = '<div class="pf-hero pending">ยังไม่ได้ตั้งทุนตั้งต้น (baseline)</div>'
    stats = (
        f'<div class="pf-stats">'
        f'<span>มูลค่ารวมตอนนี้{_help("เงินสด THB + มูลค่าเหรียญทั้งหมดตีเป็นบาท ณ ราคาสด")}: <b>฿{_baht(total)}</b></span>'
        f'<span>ทุนตั้งต้น{_help("ยอดเงินวันแรกที่เริ่มนับ ใช้เป็นฐานวัดว่าโตหรือขาดทุนกี่%")}: <b>฿{_baht(base)}</b></span>'
        f'<span>เงินสดคงเหลือ: <b>฿{_baht(pf.get("cash_thb"))}</b></span>'
        f'</div>'
    )
    holds = pf.get("holdings") or []
    rows = "".join(
        f'<li><span class="pf-coin">{html.escape(str(h.get("coin","")))}</span>'
        f'<span>{html.escape(str(h.get("amount","")))}</span>'
        f'<span>฿{_baht(h.get("value_thb"))}</span></li>'
        for h in holds
    )
    holds_html = f'<ul class="pf-holds">{rows}</ul>' if rows else ""
    return f'{_PORTFOLIO_STYLE}<section class="portfolio"><h2>กระเป๋าเงิน / สถานะพอร์ต</h2>{hero}{stats}{holds_html}</section>'


# Thai-language timeframe labels (DB owner: never show the raw "1D/240" codes to the user).
# value = Bitkub resolution (mirrors server._TF_ALLOWED) sent as ?tf=; text = human Thai.
_TF_OPTS = [("1D", "รายวัน"), ("240", "4 ชม."), ("60", "1 ชม."),
            ("15", "15 นาที"), ("5", "5 นาที"), ("1", "1 นาที")]


def _chart_box(coin):
    """The big chart, one per coin, lives inside that coin's detail (shown only in the modal).
    JS (_startCard) inits it when the modal opens and disposes it on close — one chart at a
    time, so the multi-chart fold/cram is gone. tf options are Thai-labelled (res code is the
    option value, hidden from the user)."""
    opts = "".join(
        f'<option value="{r}"{" selected" if r == "1D" else ""}>{label}</option>'
        for r, label in _TF_OPTS
    )
    return (
        f'<div class="chart-box" data-coin="{coin}">'
        f'<div class="chart-tf">⏱ <select class="tf-select">{opts}</select>'
        f'<span class="countdown">อัปเดตใน 30 วิ</span></div>'
        f'<div class="chart-canvas"><p class="chart-loading">กำลังโหลดกราฟ…</p></div>'
        f'</div>'
    )


def _technique_slot(coin):
    """Container the modal fills from /techniques/{coin} (mission item 5). Server-side stays
    HONEST-pending — never hardcode techniques; JS (_loadTech) replaces this with the ranked
    panel + 'avoid' list when the modal opens, and falls back to this text when ranked is empty."""
    return (
        f'<div class="tech-slot" data-coin="{coin}">'
        f'<label>เทคนิคแนะนำ</label>'
        f'<p class="tech-pending">กำลังจัดเตรียมคำแนะนำเทคนิค</p>'
        f'</div>'
    )


def _verdict_badge(report):
    """Compact verdict pill for the list row. Action-first: 'trade' is the hero
    (bold green + ▲ + plain-Thai 'น่าเทรด'); 'รอ' fades quiet. Unanalyzed -> honest
    'ยังไม่วิเคราะห์'. Styling lives in CSS via data-v; label/icon set here."""
    if report is None:
        return '<span class="verdict-badge" data-v="none">ยังไม่วิเคราะห์</span>'
    v = html.escape(str(report["verdict"]))
    if v == "trade":
        return '<span class="verdict-badge" data-v="trade">▲ น่าเทรด</span>'
    if v == "รอ":
        return '<span class="verdict-badge" data-v="รอ">รอ</span>'
    return f'<span class="verdict-badge" data-v="{v}">{v}</span>'


def _coin_row(coin, report):
    """Light list row: coin + verdict badge + price + tiny sparkline. NO heavy controls
    (tf/technique/buttons live in the modal). Price + spark are filled client-side from
    /ohlcv so the row stays cheap. Clicking the row opens the coin's modal."""
    return (
        f'<button class="coin-row" data-coin="{coin}">'
        f'<span class="row-coin">{coin}</span>'
        f'{_verdict_badge(report)}'
        f'<span class="row-price">—</span>'
        f'<span class="spark"></span>'
        f'</button>'
    )


# ponytail: native title tooltip + a ? bubble (self-contained inline style, no CSS-file edit).
# hover/long-press shows the plain-Thai meaning so a beginner never has to ask again.
_HELP_STYLE = ("display:inline-block;width:15px;height:15px;line-height:15px;text-align:center;"
               "border-radius:50%;background:var(--help-bg,#94a3b8);color:#fff;font-size:11px;cursor:help;margin-left:4px")


def _help(txt):
    return f'<span class="help" title="{html.escape(txt)}" style="{_HELP_STYLE}">?</span>'


def _level_th(v):
    """ราคา -> ฿x ; None (verdict 'รอ' = ยังไม่ถึงจังหวะซื้อ -> ไม่มีเป้า/SL จริง, honest)
    -> ข้อความชัดแทน '฿—' เปล่า ๆ ที่มือใหม่อ่านแล้วนึกว่าหาย."""
    return f'฿{_baht(v)}' if v is not None else '<span class="pending">รอสัญญาณ</span>'


def _coin_detail(coin, report, now, scard=None, ddcard=None):
    """The full per-coin content shown inside the modal (hidden in the page until opened).
    Holds verdict/levels/confidence/commentary + sentiment + deep-dive + technique slot +
    the big chart. JS moves this node into the modal on row-click and back on close."""
    sent = _sentiment_block(scard)
    deep = _deepdive_block(ddcard)
    if report is None:
        body = (
            f'<p class="empty">ยังไม่วิเคราะห์</p>'
            f'<button class="analyze" data-coin="{coin}">วิเคราะห์</button>'
        )
    else:
        age = int((now - report["ts"]) / 60)
        conf = int((report.get("confidence") or 0) * 100)
        rr_str = ('<span class="pending">รอสัญญาณ</span>' if report["RR"] is None
                  else f"{report['RR']:.1f}")
        eng = html.escape(str(report.get("engine", "")))   # ET-7: user sees which engine the numbers came from
        body = (
            f'<p class="verdict">{html.escape(str(report["verdict"]))} (คำแนะนำ ไม่รับประกันผล)</p>'
            f'<ul class="levels">'
            f'<li>ซื้อ (entry){_help("ราคาที่ระบบแนะนำให้เข้าซื้อ")}: {_level_th(report["entry"])}</li>'
            f'<li>ขายทำกำไร (target){_help("ราคาเป้าหมายที่แนะนำให้ขายทำกำไร — บวกค่าธรรมเนียมเทรดไป-กลับเข้าไปแล้ว")}: {_level_th(report["target"])}</li>'
            f'<li>ตัดขาดทุน (stop-loss){_help("ราคาที่ควรขายตัดใจเพื่อกันขาดทุนบาน ถ้าราคาร่วงถึงจุดนี้")}: {_level_th(report["stop_loss"])}</li>'
            f'<li>RR{_help("Risk:Reward = ความคุ้มค่า เทียบเสี่ยงขาดทุนต่อโอกาสกำไร เช่น 2.0 = เสี่ยง 1 เพื่อลุ้นกำไร 2 (ทีมตั้งเกณฑ์อย่างน้อย 2.0) — เป็น RR สุทธิหลังหักค่าธรรมเนียมแล้ว)")}: {rr_str}</li>'
            f'</ul>'
            f'<p class="fee-note" style="margin:.3rem 0 0;font-size:.78rem;color:var(--muted,#687b84);line-height:1.45">* ราคาเป้าหมาย (target) และ RR คิดรวมค่าธรรมเนียมเทรด Bitkub 0.25% ต่อครั้ง (ซื้อ+ขาย รวม ~0.5%) แล้ว — ตัวเลขจึงเป็นกำไรสุทธิหลังหักค่าธรรมเนียม</p>'
            f'<div class="confidence" style="--c:{conf}%">ความเชื่อมั่น{_help("ระบบมั่นใจคำแนะนำนี้แค่ไหน เป็นเปอร์เซ็นต์ — เป็นการประเมิน ไม่ใช่คำสัญญาผลลัพธ์")} {conf}%</div>'
            f'<p class="updated">ล่าสุด {age} นาทีที่แล้ว</p>'
        )
        # commentary (บทวิเคราะห์) ย้ายไปไว้ใต้กราฟ (owner: ให้กราฟเด่นก่อน อ่านข้อความทีหลัง)
        commentary = (
            f'<div class="commentary-box"><h4>บทวิเคราะห์</h4>'
            f'<p class="commentary">{_md_lite(report.get("commentary",""))}</p></div>'
        )
        eng_attr = f' data-engine="{eng}"'
        return (
            f'<div class="coin-detail" data-coin="{coin}"{eng_attr} hidden>'
            f'<h3>{coin}</h3>{body}{_technique_slot(coin)}{sent}{deep}'
            f'{_chart_box(coin)}{commentary}'
            f'</div>'
        )
    return (
        f'<div class="coin-detail" data-coin="{coin}" hidden>'
        f'<h3>{coin}</h3>{body}{_technique_slot(coin)}{sent}{deep}{_chart_box(coin)}'
        f'</div>'
    )


# ponytail: vanilla-JS button wiring + spinner. backend was already done; the
# buttons just had no client. No framework — fetch + poll /jobs + reload.
_SCRIPT = """<style>
.spinner{display:inline-block;width:14px;height:14px;border:2px solid var(--line-strong,#bbb);
border-top-color:var(--accent-deep,#222);border-radius:50%;animation:spin .7s linear infinite;
vertical-align:middle;margin-right:4px}
@keyframes spin{to{transform:rotate(360deg)}}
.busy{opacity:.55}.status{color:var(--muted,#555);font-style:italic}
button[disabled]{cursor:progress}
</style>
<script>
const engineVal=()=>document.querySelector('.ab-engine')?.value||'';
const modelVal=()=>document.querySelector('.ab-model')?.value||'';
function spin(el){el.classList.add('busy');
  let s=el.querySelector('.status');
  if(!s){s=document.createElement('p');s.className='status';el.appendChild(s);}
  s.innerHTML='<span class="spinner"></span> กำลังวิเคราะห์...';}
async function poll(coins){while(true){
  await new Promise(r=>setTimeout(r,1500));
  const st=await Promise.all(coins.map(c=>fetch('/jobs/'+c).then(r=>r.json())));
  if(st.every(j=>j.state==='done'||j.state==='error'))return;}}
document.addEventListener('click',async e=>{
  const one=e.target.closest('.analyze');
  if(one){const coin=one.dataset.coin,detail=one.closest('.coin-detail');one.disabled=true;
    spin(detail);
    await fetch('/analyze/'+coin+'?engine='+encodeURIComponent(engineVal())+'&model='+encodeURIComponent(modelVal()),{method:'POST'});
    await poll([coin]);location.reload();return;}
  const all=e.target.closest('.analyze-all');
  if(all){all.disabled=true;all.textContent='⏳ กำลังวิเคราะห์ทั้งกระดาน...';
    await fetch('/analyze-all?engine='+encodeURIComponent(engineVal())+'&model='+encodeURIComponent(modelVal()),{method:'POST'});
    const coins=[...document.querySelectorAll('.coin-row')].map(r=>r.dataset.coin);
    await poll(coins);location.reload();}
});
</script>"""


# ponytail: vanilla-JS chart (lightweight-charts, vendored /vendor route). One chart at a time:
# it inits when the modal opens (_startCard) and disposes on close (_stopCard), so charts never
# stack/fold. Auto-refresh re-fetches candles/overlay/markers every 30s with a visible countdown.
# NO LLM in the loop (analysis stays on the manual button). EMA20/Bollinger are plain math off the
# candle closes — charting math, not the assembler's ranking/null logic (stays server-side).
_CHART_SCRIPT = """<style>
.chart-box{margin-top:8px;border:1px solid var(--line,#e5e7eb)}
.chart-tf{padding:4px 8px;font-size:13px;border-bottom:1px solid var(--line,#eee);display:flex;align-items:center;gap:8px}
.countdown{margin-left:auto;color:var(--muted,#666);font-size:12px}
.chart-canvas{position:relative;height:320px}
.chart-loading,.chart-empty{padding:12px;color:var(--muted,#666);font-style:italic}
.chart-tag{position:absolute;top:6px;left:8px;z-index:3;background:var(--chart-tag-bg,rgba(255,255,255,.85));
  color:var(--ink,#17262f);padding:4px 8px;border-radius:4px;font-size:12px;line-height:1.4;pointer-events:none}
</style>
<script>
let _libP;
function _lib(){return _libP||(_libP=new Promise((res,rej)=>{
  const s=document.createElement('script');s.src='/vendor/lightweight-charts.js';
  s.onload=()=>res(window.LightweightCharts);s.onerror=rej;document.head.appendChild(s);}));}
function _esc(s){const d=document.createElement('div');d.textContent=s==null?'':String(s);return d.innerHTML;}
function _ema(c,p){const k=2/(p+1);let e=null;const out=[];
  for(let i=0;i<c.length;i++){const v=c[i].close;e=e==null?v:v*k+e*(1-k);
    if(i>=p-1)out.push({time:c[i].time,value:e});}return out;}
function _boll(c,p,m){const up=[],mid=[],lo=[];
  for(let i=p-1;i<c.length;i++){let s=0;for(let j=i-p+1;j<=i;j++)s+=c[j].close;const mean=s/p;
    let v=0;for(let j=i-p+1;j<=i;j++){const d=c[j].close-mean;v+=d*d;}const sd=Math.sqrt(v/p);
    up.push({time:c[i].time,value:mean+m*sd});mid.push({time:c[i].time,value:mean});
    lo.push({time:c[i].time,value:mean-m*sd});}return{up,mid,lo};}
const _MAX_MARKERS=6;                               // markers item4: show only the latest few patterns, not one on every bar
function _cssVar(name,fallback){           // read a theme token off <html> so the chart matches the active theme
  const v=getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v||fallback;}
function _drawChart(LW,el,candles,ov,markers){
  const bg=_cssVar('--chart-bg','#fff'),txt=_cssVar('--chart-text','#333'),
        grid=_cssVar('--chart-grid','#f3f4f6'),bord=_cssVar('--line','#e5e7eb');
  const chart=LW.createChart(el,{width:el.clientWidth,height:320,
    layout:{background:{color:bg},textColor:txt},
    grid:{vertLines:{color:grid},horzLines:{color:grid}},
    rightPriceScale:{borderColor:bord},
    timeScale:{borderColor:bord,timeVisible:true}});
  const cs=chart.addCandlestickSeries();
  cs.setData(candles.map(c=>({time:c.time,open:c.open,high:c.high,low:c.low,close:c.close})));
  const line=(data,color,style)=>chart.addLineSeries({color,lineWidth:1,priceLineVisible:false,
    lastValueVisible:false,lineStyle:style||0,crosshairMarkerVisible:false}).setData(data);
  line(_ema(candles,20),'#f59e0b');               // EMA20 (amber)
  const b=_boll(candles,20,2);
  line(b.up,'#9ca3af');line(b.lo,'#9ca3af');line(b.mid,'#9ca3af',2);  // Bollinger band (grey, mid dashed)
  // price lines — skip nulls (pl null-guards: missing key -> undefined != null -> skipped)
  const pl=(price,color,title)=>{if(price!=null)cs.createPriceLine({price,color,lineWidth:1,
    lineStyle:2,axisLabelVisible:true,title});};
  const L=(ov&&ov.levels)||{};                      // entry/target/SL (verdict 'รอ' -> null)
  pl(L.entry,'#16a34a','entry');pl(L.target,'#2563eb','target');pl(L.stop_loss,'#dc2626','SL');
  const C=(ov&&ov.patterns&&ov.patterns.chart)||{}; // S/R price levels (tf-independent; breakout is a string, not a line)
  pl(C.support,'#0891b2','S');pl(C.resistance,'#7c3aed','R');
  // candlestick-pattern markers — time/dir from backend (∈ candle time-domain), never JS-guessed.
  // keep only the latest _MAX_MARKERS so the chart stays readable (markers arrive time-sorted).
  if(markers&&markers.length){const recent=markers.slice(-_MAX_MARKERS);
    cs.setMarkers(recent.map(m=>({time:m.time,
    position:m.dir>0?'belowBar':'aboveBar',color:m.dir>0?'#16a34a':'#dc2626',
    shape:m.dir>0?'arrowUp':'arrowDown',text:m.label})));}
  chart.timeScale().fitContent();
  // corner label: situation + technique 1-2-3 (already top-3 from the assembler)
  const techs=((ov&&ov.techniques)||[]).map((t,i)=>(i+1)+'. '+_esc(t.name!=null?t.name:t)).join('  ');
  const tag=document.createElement('div');tag.className='chart-tag';
  tag.innerHTML='<b>สภาพ:</b> '+_esc((ov&&ov.situation)||'—')+'<br><b>เทคนิค:</b> '+(techs||'—');
  el.appendChild(tag);
  return chart;                                     // caller owns lifecycle (dispose before redraw, resize)
}
async function _load(box){
  const coin=box.dataset.coin,tf=box.querySelector('.tf-select').value;
  const canvas=box.querySelector('.chart-canvas');
  try{
    const LW=await _lib();
    const tail=coin+'?limit=200&tf='+encodeURIComponent(tf);
    const [candles,ov,markers]=await Promise.all([      // overlay is tf-independent; refetch is cheap, keeps it simple
      fetch('/ohlcv/'+tail).then(r=>r.json()),
      fetch('/overlay/'+coin).then(r=>r.json()),
      fetch('/markers/'+tail).then(r=>r.json())]);
    if(box._chart){box._chart.remove();box._chart=null;}   // dispose old before redraw — no canvas stacking / leak
    canvas.innerHTML='';
    if(!candles.length){canvas.innerHTML='<p class="chart-empty">ยังไม่มีข้อมูลกราฟ</p>';return;}
    box._chart=_drawChart(LW,canvas,candles,ov,markers);
    // ponytail: refresh recreates the chart each 30s (resets user zoom). In-place setData if the desk wants zoom kept across refresh.
    if(!box._ro){box._ro=new ResizeObserver(()=>box._chart&&box._chart.applyOptions({width:canvas.clientWidth}));box._ro.observe(canvas);}
  }catch(err){if(!box._chart)canvas.innerHTML='<p class="chart-empty">โหลดกราฟไม่สำเร็จ</p>';}  // keep a working chart on a transient refresh error
}
const _REFRESH=30;                                  // seconds between auto-refreshes (candles/overlay/markers only — never LLM)
function _startCard(box){
  let n=_REFRESH;const cd=box.querySelector('.countdown');
  _load(box);                                       // first paint when the modal opens
  box._timer=setInterval(()=>{n--;
    if(n<=0){_load(box);n=_REFRESH;}                 // countdown hit 0 -> refresh data + reset
    if(cd)cd.textContent='อัปเดตใน '+n+' วิ';},1000);
}
function _stopCard(box){                             // modal closed -> stop refresh + free the chart
  if(box._timer){clearInterval(box._timer);box._timer=null;}
  if(box._chart){box._chart.remove();box._chart=null;}
  if(box._ro){box._ro.disconnect();box._ro=null;}
}
document.addEventListener('change',e=>{
  const sel=e.target.closest('.tf-select');if(sel)_load(sel.closest('.chart-box'));   // tf change redraws immediately
});
</script>"""


# ponytail: list + modal + sparkline wiring (P7.3 UX overhaul). Rows are cheap; each fills its
# price + SVG sparkline from one /ohlcv fetch (no charting lib for the spark — inline polyline).
# Click a row -> move that coin's .coin-detail into the modal + start its chart; close/click-outside/
# Esc -> stop the chart and move the detail back. One chart alive at a time.
_UI_SCRIPT = """<style>
main.list{display:flex;flex-direction:column;gap:.5rem;width:min(100% - 2rem,60rem);margin:0 auto;padding:1.25rem 0 2rem}
.coin-row{display:flex;align-items:center;gap:.85rem;width:100%;text-align:left;
  padding:.7rem 1rem;border:1px solid var(--line,#cbd6db);border-radius:10px;
  background:var(--surface-raised,#fff);box-shadow:var(--shadow,0 6px 18px rgba(30,51,62,.06));cursor:pointer}
.coin-row:hover{border-color:var(--accent,#3f6b86);background:var(--accent-pale,#dbe8ee)}
.row-coin{font-weight:780;font-size:1.02rem;min-width:4.5rem;color:var(--ink,#17262f)}
.verdict-badge{padding:.12rem .55rem;border-radius:999px;font-size:.72rem;font-weight:800;
  background:var(--surface-chip,#e3e9ec);color:var(--ink-soft,#425761);white-space:nowrap}
/* action-first: 'trade' = hero. loud green, bigger, bold, glowing ring so the eye lands here first. */
.verdict-badge[data-v="trade"]{background:var(--trade,#15a34a);color:#fff;font-size:.82rem;font-weight:900;
  padding:.2rem .7rem;letter-spacing:.01em;box-shadow:0 0 0 2px rgba(21,163,74,.22),0 2px 6px rgba(21,163,74,.35)}
/* 'รอ' = quiet. faded grey, smaller, low contrast so it never competes for attention. */
.verdict-badge[data-v="รอ"]{background:var(--surface-sunken,#eef2f4);color:var(--muted,#9aa9b1);font-size:.68rem;font-weight:700;opacity:.85}
.verdict-badge[data-v="none"]{background:transparent;border:1px dashed var(--line-strong,#aebdc4);color:var(--muted,#687b84)}
/* whole row of a 'trade' coin lifts: soft green wash + green left rail = scannable in one glance. */
.coin-row:has(.verdict-badge[data-v="trade"]){border-left:4px solid var(--trade,#15a34a);background:var(--trade-wash,#f1faf4)}
.coin-row:has(.verdict-badge[data-v="trade"]):hover{background:var(--trade-wash-hover,#e3f5ea)}
.coin-row:has(.verdict-badge[data-v="trade"]) .row-coin{color:var(--trade-ink,#0f7a37)}
.row-price{margin-left:auto;font-variant-numeric:tabular-nums;font-weight:700;color:var(--ink,#17262f)}
.spark{display:inline-flex;width:72px;height:22px}
.coin-detail[hidden]{display:none}
.modal-overlay{position:fixed;inset:0;z-index:50;display:flex;align-items:flex-start;justify-content:center;
  padding:4vh 1rem;background:rgba(23,38,47,.55);overflow:auto}
.modal-overlay[hidden]{display:none}
.modal{position:relative;width:min(100%,46rem);max-height:92vh;overflow:auto;padding:1.4rem 1.4rem 1.8rem;
  border-radius:14px;background:var(--surface-raised,#fff);box-shadow:0 24px 60px rgba(23,38,47,.35)}
.modal-close{position:absolute;top:.6rem;right:.6rem;width:2.2rem;height:2.2rem;min-height:0;padding:0;
  border-radius:50%;font-size:1.2rem;line-height:1;font-weight:700}
.tech-slot{margin:1rem 0;padding:.7rem .85rem;border:1px dashed var(--line-strong,#aebdc4);border-radius:9px;background:var(--surface-sunken,#f4f7f8)}
.tech-slot label{display:block;font-size:.72rem;font-weight:800;letter-spacing:.045em;color:var(--muted,#687b84);margin-bottom:.2rem}
.tech-pending{margin:0;color:var(--muted,#687b84);font-style:italic;font-size:.86rem}
.tech-situation{margin:.1rem 0 .45rem;font-size:.82rem;color:var(--ink-soft,#425761)}
.tech-ranked{list-style:none;margin:.2rem 0 0;padding:0;display:flex;flex-direction:column;gap:.3rem}
.tech-item{display:grid;grid-template-columns:1.6rem 1fr;gap:.15rem .55rem;align-items:baseline;
  padding:.4rem .55rem;border:1px solid var(--line,#cbd6db);border-radius:7px;background:var(--surface-raised,#fff);cursor:pointer}
.tech-item:hover,.tech-item:focus{border-color:var(--accent,#3f6b86);outline:none}
.tech-rank{grid-row:1/3;display:inline-flex;align-items:center;justify-content:center;width:1.6rem;height:1.6rem;
  border-radius:50%;background:var(--accent,#3f6b86);color:#fff;font-weight:800;font-size:.8rem}
.tech-name{font-weight:700;color:var(--ink,#17262f)}
.tech-note,.tech-ind{grid-column:2;font-size:.78rem;color:var(--muted,#687b84);display:none}
.tech-item.open .tech-note,.tech-item.open .tech-ind{display:block}
.tech-ind{letter-spacing:.02em}
.tech-avoid-h{margin:.6rem 0 .15rem;font-size:.72rem;font-weight:800;letter-spacing:.03em;color:var(--danger,#dc2626)}
.tech-avoid{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:.12rem}
.tech-avoid li{color:var(--danger,#dc2626);font-size:.82rem}
</style>
<script>
function _spark(row,closes){
  if(closes.length<2)return;
  const w=72,h=22,min=Math.min(...closes),max=Math.max(...closes),rng=(max-min)||1;
  const pts=closes.map((c,i)=>(i/(closes.length-1)*w).toFixed(1)+','+(h-((c-min)/rng)*(h-2)-1).toFixed(1)).join(' ');
  const up=closes[closes.length-1]>=closes[0];
  row.querySelector('.spark').innerHTML='<svg width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'" '+
    'preserveAspectRatio="none"><polyline fill="none" stroke="'+(up?'#16a34a':'#dc2626')+
    '" stroke-width="1.5" points="'+pts+'"/></svg>';
}
function _initRows(){document.querySelectorAll('.coin-row').forEach(async row=>{
  try{
    const candles=await fetch('/ohlcv/'+row.dataset.coin+'?limit=48&tf=1D').then(r=>r.json());
    if(!candles.length)return;
    const closes=candles.map(c=>c.close);
    _spark(row,closes);
    row.querySelector('.row-price').textContent='฿'+closes[closes.length-1].toLocaleString();
  }catch(e){}
});}
// technique panel — ALL content from /techniques (canon is backend-owned, never hardcoded here).
// ranked: numbered, click/Enter a row to reveal its note + indicators. avoid: red 'ห้ามใช้' list.
function _renderTech(slot,d){
  const ranked=(d&&d.ranked)||[],avoid=(d&&d.avoid)||[];
  if(!ranked.length&&!avoid.length){      // honest-empty: not analyzed yet -> keep the pending text
    slot.innerHTML='<label>เทคนิคแนะนำ</label><p class="tech-pending">กำลังจัดเตรียมคำแนะนำเทคนิค</p>';return;}
  let h='<label>เทคนิคแนะนำ</label>';
  if(d.situation)h+='<p class="tech-situation">สภาพ: '+_esc(d.situation)+'</p>';
  if(ranked.length)h+='<ol class="tech-ranked">'+ranked.map(t=>
    '<li class="tech-item" tabindex="0" title="'+_esc(t.note||'')+'">'+
    '<span class="tech-rank">'+_esc(t.rank!=null?t.rank:'')+'</span>'+
    '<span class="tech-name">'+_esc(t.name)+'</span>'+
    (t.note?'<span class="tech-note">'+_esc(t.note)+'</span>':'')+
    ((t.indicators_used&&t.indicators_used.length)?'<span class="tech-ind">อินดิเคเตอร์: '+_esc(t.indicators_used.join(', '))+'</span>':'')+
    '</li>').join('')+'</ol>';
  if(avoid.length)h+='<p class="tech-avoid-h">ห้ามใช้</p><ul class="tech-avoid">'+
    avoid.map(a=>'<li>✕ '+_esc(a)+'</li>').join('')+'</ul>';
  slot.innerHTML=h;
}
function _loadTech(detail,coin){
  const slot=detail.querySelector('.tech-slot');if(!slot)return;
  if(detail._techAbort)detail._techAbort.abort();
  const ac=('AbortController'in window)?new AbortController():null;detail._techAbort=ac;
  fetch('/techniques/'+encodeURIComponent(coin),{signal:ac?ac.signal:undefined})
    .then(r=>r.ok?r.json():null).then(d=>{if(d)_renderTech(slot,d);}).catch(()=>{});  // transient/abort -> keep pending text
}
let _openBox=null,_openDetail=null,_openHome=null;
const _overlay=()=>document.querySelector('.modal-overlay');
function _openModal(coin){
  const detail=document.querySelector('.coin-detail[data-coin="'+(window.CSS&&CSS.escape?CSS.escape(coin):coin)+'"]');
  if(!detail)return;
  _openDetail=detail;_openHome=detail.parentNode;
  detail.hidden=false;_overlay().querySelector('.modal-body').appendChild(detail);
  _overlay().hidden=false;document.body.style.overflow='hidden';
  _loadTech(detail,coin);                 // fill the technique panel from /techniques (one-shot, no timer)
  const box=detail.querySelector('.chart-box');
  if(box){_openBox=box;_startCard(box);}
}
function _closeModal(){
  if(_openBox){_stopCard(_openBox);_openBox=null;}
  if(_openDetail){
    if(_openDetail._techAbort){_openDetail._techAbort.abort();_openDetail._techAbort=null;}  // cancel in-flight tech fetch
    _openDetail.hidden=true;_openHome.appendChild(_openDetail);_openDetail=null;}
  _overlay().hidden=true;document.body.style.overflow='';
}
document.addEventListener('click',e=>{
  const ti=e.target.closest('.tech-item');if(ti){ti.classList.toggle('open');return;}  // info-only: reveal note/indicators, never touches the chart
  const row=e.target.closest('.coin-row');if(row){_openModal(row.dataset.coin);return;}
  if(e.target.closest('.modal-close')||e.target===_overlay())_closeModal();   // click-outside = the backdrop itself
});
document.addEventListener('keydown',e=>{   // keyboard: Enter/Space toggles a focused technique row
  if((e.key==='Enter'||e.key===' ')&&e.target.classList&&e.target.classList.contains('tech-item')){
    e.preventDefault();e.target.classList.toggle('open');}
});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&_overlay()&&!_overlay().hidden)_closeModal();});
if(document.readyState!=='loading')_initRows();else document.addEventListener('DOMContentLoaded',_initRows);
</script>"""


# ponytail: theme toggle wiring. The pre-render head script already set .dark from
# localStorage/OS; this only handles the click (flip class + persist + sync icon) and, if a
# chart modal is open, redraws it so lightweight-charts (canvas, can't inherit CSS) re-themes live.
# ponytail: fill the wallet/P&L panel from /portfolio (live prices, same source as the chart)
# WITHOUT putting a live fetch on the cache-only /report path. Refresh on load + every 60s.
# Empty/err -> leave the slot's server-rendered content (or empty) untouched.
_PORTFOLIO_SCRIPT = """<script>
(function(){
  const slot=document.getElementById('pf-slot');if(!slot)return;
  const load=()=>fetch('/portfolio').then(r=>r.text()).then(h=>{if(h&&h.trim())slot.innerHTML=h;}).catch(()=>{});
  load();setInterval(load,60000);
})();
</script>"""


_THEME_SCRIPT = """<script>
(function(){
  const btn=document.querySelector('.theme-toggle');if(!btn)return;
  const sync=()=>{const dark=document.documentElement.classList.contains('dark');
    btn.textContent=dark?'☀️':'🌙';
    btn.setAttribute('aria-pressed',dark?'true':'false');};
  sync();
  btn.addEventListener('click',()=>{
    const dark=document.documentElement.classList.toggle('dark');
    try{localStorage.setItem('aitrade-theme',dark?'dark':'light');}catch(e){}
    sync();
    // live re-theme of an open chart: canvas can't pick up CSS vars, so redraw it (if a modal is open).
    if(typeof _openBox!=='undefined'&&_openBox&&typeof _load==='function')_load(_openBox);
  });
})();
</script>"""


def render_dashboard(reports, now, sentiment=None, deepdive=None, notifications=None, portfolio=None):
    """reports: dict coin -> report|None. sentiment/deepdive: optional dict coin -> card|None
    (P2 Step 2 / P3 §4). notifications: None -> no section (back-compat), [] -> empty section,
    [..] -> feed rows. portfolio: None -> no panel (back-compat), dict -> wallet/P&L panel.
    Full HTML page: light list of rows + one modal the rows open."""
    sentiment = sentiment or {}
    deepdive = deepdive or {}
    rows = "".join(_coin_row(c, reports.get(c)) for c in reports)
    details = "".join(
        _coin_detail(c, reports.get(c), now, sentiment.get(c), deepdive.get(c)) for c in reports
    )
    return f"""<!doctype html>
<html lang="th"><head><meta charset="utf-8"><title>AITrade</title>
<script>
/* Set the theme on <html> BEFORE the body paints so a dark-mode refresh never flashes white.
   Stored choice ('dark'/'light') wins; first visit falls back to the OS prefers-color-scheme. */
(function(){{try{{var t=localStorage.getItem('aitrade-theme');
  if(!t)t=(window.matchMedia&&matchMedia('(prefers-color-scheme: dark)').matches)?'dark':'light';
  if(t==='dark')document.documentElement.classList.add('dark');}}catch(e){{}}}})();
</script>
<style>{_CSS}</style></head>
<body>
<header>
  <button class="theme-toggle" type="button" aria-label="สลับธีมสว่าง/มืด" title="สลับธีมสว่าง/มืด">🌙</button>
  <h1>AITrade — กระดานวิเคราะห์คริปโต</h1>
  <label>ตลาด: {_market_selector()}</label>
  <label>โมเดล (A/B): {_model_selector()}</label>
  <label>อินดิเคเตอร์ (A/B): {_engine_selector()}</label>
  <button class="analyze-all">วิเคราะห์ทั้งกระดาน</button>
  <button class="auto-hand" disabled title="อัตโนมือ — เปิดใน Phase 5">อัตโนมือ (เร็ว ๆ นี้)</button>
</header>
<div id="pf-slot">{_portfolio_block(portfolio)}</div>
<main class="list">{rows}</main>
<div class="modal-overlay" hidden><div class="modal"><button class="modal-close" aria-label="ปิด">×</button>
<div class="modal-body"></div></div></div>
<div class="details-store" hidden>{details}</div>
{_notifications_block(notifications)}<footer><p class="disclaimer">{html.escape(DISCLAIMER)}</p>
<p class="fee-disclaimer" style="margin:.35rem 0 0;font-size:.8rem;color:var(--muted,#687b84);line-height:1.5">💸 เป้าหมายขาย (target) และ RR ของทุกเหรียญ คิดรวมค่าธรรมเนียมเทรด Bitkub 0.25% ต่อครั้ง (ซื้อ+ขาย รวม ~0.5%) ไว้แล้ว — ตัวเลขที่เห็นเป็นกำไรสุทธิหลังหักค่าธรรมเนียม</p></footer>
{_SCRIPT}
{_CHART_SCRIPT}
{_UI_SCRIPT}
{_PORTFOLIO_SCRIPT}
{_THEME_SCRIPT}
</body></html>"""
