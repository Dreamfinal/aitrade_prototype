"""output/cockpit.py — Wave 6 decision cockpit (XAUUSD), rendered as a self-contained HTML page.

One screen that is (a) Rex's live trading tool and (b) a window for the owner to see what Rex
saw and decided. Action-first order: a PERMANENT honesty bar (Wave 5 verdict: engine = weak hint,
not a green light) sits on top, then Rex's call, then the raw evidence, chart, live portfolio, and
a disabled Execute button (the Wave 7 seam). Pure-ish: takes the evidence dict + optional verdict +
candle rows and returns a string — no network here (the route fetches; positions/account load
client-side like the dashboard does).
"""
import html
import json
import time

_OHLCV_LIB = "/vendor/lightweight-charts.js"

_CSS = """
:root{--bg:#0e1117;--card:#171b22;--ink:#e6e6e6;--mut:#8b949e;--up:#26a269;--dn:#e01b24;--amber:#e5a50a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:'Segoe UI',Tahoma,sans-serif;font-size:15px}
.wrap{max-width:1000px;margin:0 auto;padding:16px}
.nav{display:flex;gap:14px;align-items:center;margin-bottom:12px;font-size:14px}
.nav a{color:var(--mut);text-decoration:none}.nav a:hover{color:var(--ink)}
.card{background:var(--card);border:1px solid #222831;border-radius:10px;padding:14px 16px;margin-bottom:14px}
.honesty{border-left:5px solid var(--amber);background:#1d1a10}
.honesty .h{font-weight:700;color:var(--amber)}
.honesty .s{color:#d8b24a;font-size:14px;margin-top:4px}
h1{font-size:20px;margin:0 0 4px}.sub{color:var(--mut);font-size:13px}
.callrow{display:flex;gap:18px;flex-wrap:wrap;align-items:baseline}
.act{font-size:24px;font-weight:800}.long{color:var(--up)}.short{color:var(--dn)}.flat{color:var(--mut)}
.lvls{color:var(--mut);font-size:14px}
.conf{height:10px;background:#222;border-radius:6px;overflow:hidden;margin:8px 0}
.conf>i{display:block;height:100%;background:var(--up)}
.reason{margin-top:8px;white-space:pre-wrap;line-height:1.5}
table{width:100%;border-collapse:collapse;font-size:14px}
td{padding:6px 4px;border-bottom:1px solid #222831;vertical-align:middle}
.track{position:relative;height:14px;background:#1c222b;border-radius:3px}
.track .mid{position:absolute;left:50%;top:0;bottom:0;width:1px;background:#3a4250}
.track .fill{position:absolute;top:0;bottom:0;border-radius:3px}
.muted{color:var(--mut)}.num{font-variant-numeric:tabular-nums}
button.exec{background:#222831;color:var(--mut);border:1px solid #2c333d;border-radius:8px;
 padding:10px 18px;font-size:15px;cursor:not-allowed}
.disc{color:var(--mut);font-size:12px;margin-top:18px;text-align:center}
#chart{height:320px}
"""


def _ago(ts):
    if not ts:
        return ""
    mins = max(0, int((time.time() - ts) / 60))
    if mins < 1:
        return "เมื่อสักครู่"
    if mins < 60:
        return f"เมื่อ {mins} นาทีที่แล้ว"
    return f"เมื่อ {mins // 60} ชม.ที่แล้ว"


def _fmt(v, nd=2):
    if v is None:
        return "—"
    try:
        return f"{float(v):,.{nd}f}"
    except (TypeError, ValueError):
        return html.escape(str(v))


def _forecast_bar(f):
    """±20 forecast -> a centered bar; right(green)/left(red), width ∝ |f|/20."""
    f = max(-20.0, min(20.0, float(f)))
    pct = abs(f) / 20.0 * 50.0
    if f >= 0:
        style = f"left:50%;width:{pct:.0f}%;background:var(--up)"
    else:
        style = f"left:{50 - pct:.0f}%;width:{pct:.0f}%;background:var(--dn)"
    return f'<div class="track"><span class="mid"></span><span class="fill" style="{style}"></span></div>'


def _honesty(trust):
    return (f'<div class="card honesty"><div class="h">⚠️ {html.escape(trust.get("headline",""))}</div>'
            f'<div class="s">{html.escape(trust.get("short_side",""))} · '
            f'input เด่นสุด: {html.escape(str(trust.get("top_input","")))}</div></div>')


def _rex_call(verdict):
    if not verdict:
        return ('<div class="card"><h1>Rex\'s call</h1>'
                '<div class="muted">Rex ยังไม่ตัดสินรอบนี้ — อ่าน evidence ด้านล่างแล้ว POST /smartmoney/verdict</div></div>')
    act = verdict.get("action", "flat")
    conf = int(verdict.get("confidence", 0) or 0)
    reason = html.escape(str(verdict.get("reasoning", "")))
    lv = (f'entry {_fmt(verdict.get("entry"))} · SL {_fmt(verdict.get("sl"))} · '
          f'target {_fmt(verdict.get("target"))} · RR {_fmt(verdict.get("rr"),1)} · '
          f'size {_fmt(verdict.get("size"),3)}')
    return (f'<div class="card"><h1>Rex\'s call <span class="sub">{_ago(verdict.get("ts"))}</span></h1>'
            f'<div class="callrow"><span class="act {html.escape(act)}">{html.escape(act.upper())}</span>'
            f'<span class="lvls num">{lv}</span></div>'
            f'<div class="conf"><i style="width:{conf}%"></i></div>'
            f'<div class="sub">ความมั่นใจ {conf}% · แนะนำ ไม่การันตี</div>'
            f'<div class="reason">{reason}</div></div>')


def _evidence_panel(ev):
    rows = []
    for r in ev.get("rules", []):
        rows.append(
            f'<tr><td>{html.escape(r["name"])}</td>'
            f'<td style="width:45%">{_forecast_bar(r["forecast"])}</td>'
            f'<td class="num">{_fmt(r["forecast"],1)}</td>'
            f'<td class="muted">{html.escape(r.get("note",""))}</td></tr>')
    w = ev.get("weights", {})
    wtxt = " · ".join(f"{k}×{int(v)}" for k, v in w.items())
    return (f'<div class="card"><h1>Evidence <span class="sub">XAUUSD · ราคา {_fmt(ev.get("price"))} · '
            f'ATR {_fmt(ev.get("atr"))}</span></h1>'
            f'<table>{"".join(rows)}</table>'
            f'<div class="sub" style="margin-top:8px">combined <b class="num">{_fmt(ev.get("combined"),1)}</b> '
            f'· FDM {_fmt(ev.get("fdm"),2)} · weights {html.escape(wtxt)}</div></div>')


def _chart(ev, verdict, candles):
    if not candles:
        return '<div class="card"><h1>Chart</h1><div class="muted">ดึงราคาไม่ได้ (terminal ปิด?)</div></div>'
    lv = verdict or ev.get("signal", {})
    lines = {"entry": lv.get("entry"), "sl": lv.get("sl"), "target": lv.get("target")}
    return f"""<div class="card"><h1>XAUUSD</h1><div id="chart"></div></div>
<script src="{_OHLCV_LIB}"></script>
<script>
(function(){{
  var el=document.getElementById('chart'); if(!window.LightweightCharts){{el.textContent='โหลดชาร์ตไม่ได้';return;}}
  var c=LightweightCharts.createChart(el,{{height:320,layout:{{background:{{color:'#171b22'}},textColor:'#8b949e'}},
    grid:{{vertLines:{{color:'#222831'}},horzLines:{{color:'#222831'}}}},timeScale:{{timeVisible:true}}}});
  var s=c.addCandlestickSeries({{upColor:'#26a269',downColor:'#e01b24',borderVisible:false,
    wickUpColor:'#26a269',wickDownColor:'#e01b24'}});
  s.setData({json.dumps(candles)});
  var L={json.dumps({k: v for k, v in lines.items() if v})};
  var col={{entry:'#e6e6e6',sl:'#e01b24',target:'#26a269'}};
  for(var k in L){{s.createPriceLine({{price:L[k],color:col[k],lineWidth:1,lineStyle:2,title:k}});}}
  c.timeScale().fitContent();
}})();
</script>"""


def _portfolio():
    return """<div class="card"><h1>พอร์ต demo (สด)</h1>
<div id="acct" class="muted">กำลังโหลด…</div><div id="pos"></div></div>
<script>
fetch('/account').then(r=>r.json()).then(a=>{
  document.getElementById('acct').innerHTML = a && a.equity!=null
    ? 'equity <b>'+Number(a.equity).toLocaleString()+' '+(a.currency||'')+'</b> · balance '+Number(a.balance).toLocaleString()+' · P/L '+Number(a.profit||0).toLocaleString()
    : 'terminal ปิดอยู่ (ดูพอร์ตไม่ได้)';
}).catch(()=>{document.getElementById('acct').textContent='terminal ปิดอยู่';});
fetch('/positions').then(r=>r.json()).then(ps=>{
  if(!ps||!ps.length){document.getElementById('pos').innerHTML='<div class="muted" style="margin-top:6px">ยังไม่มีไม้เปิด (Wave 7 ผลเทรดจะมาลงที่นี่)</div>';return;}
  document.getElementById('pos').innerHTML='<table>'+ps.map(p=>'<tr><td>'+p.symbol+'</td><td>'+p.volume+'</td><td class="num">'+p.price_open+'</td><td class="num">'+Number(p.profit).toLocaleString()+'</td></tr>').join('')+'</table>';
}).catch(()=>{});
</script>"""


def render_cockpit(evidence: dict, verdict: dict | None = None, candles=None) -> str:
    """evidence dict (+ optional Rex verdict + candle rows) -> full HTML page. Never raises."""
    ev = evidence or {}
    err = ev.get("error")
    body = [
        '<div class="nav"><b>🎛️ Decision Cockpit</b>'
        '<a href="/report">← เมนูเก่า (/report)</a>'
        '<a href="/smartmoney">evidence JSON</a></div>',
        _honesty(ev.get("trust", {})),
    ]
    if err:
        body.append(f'<div class="card"><div class="dn">⚠️ {html.escape(str(err))}</div></div>')
    body.append(_rex_call(verdict))
    body.append(_evidence_panel(ev))
    body.append(_chart(ev, verdict, candles))
    body.append(_portfolio())
    body.append('<div class="card"><button class="exec" disabled '
                'title="ใส่กลยุทธ์ที่ body/strategy.py แล้วรัน body/run_once">▶ Execute</button>'
                '<span class="muted" style="margin-left:10px">order path = body/run_once (ใส่กลยุทธ์ที่ body/strategy.py)</span></div>')
    body.append('<div class="disc">ข้อมูลนี้สร้างโดย AI เพื่อการศึกษา/ช่วยตัดสินใจ ไม่ใช่คำการันตีกำไร</div>')
    return (f'<!doctype html><html lang="th"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Cockpit — XAUUSD</title><style>{_CSS}</style></head>'
            f'<body><div class="wrap">{"".join(body)}</div></body></html>')
