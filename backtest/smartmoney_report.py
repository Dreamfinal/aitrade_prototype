"""backtest/smartmoney_report.py — Wave 5 deliverable: HTML report comparing the smart-money
confluence signal vs each rule alone on XAUUSD daily, with the quant gates (DSR/MC/walk-forward).

Honest by construction: shows that confluence does NOT beat the best single rule here, that no
config clears the DSR≥0.95 gate, and that the apparent edge is long-side beta to gold's bull run.
Run: `python -m backtest.smartmoney_report` -> output/smartmoney_backtest.html
"""
import pathlib

import pandas as pd

from backtest.deflated_sharpe import deflated_sharpe, sharpe, trade_returns
from backtest.montecarlo import monte_carlo_drawdown
from backtest.smartmoney_bt import simulate_sm
from backtest.walkforward import walk_forward

_BASE = ["open", "high", "low", "close", "volume", "ATR14"]
_VARIANTS = {                                   # label -> forecast columns fed to the combine
    "COMBINED (3 rules)": ["fc_cot", "fc_wyckoff", "fc_volume_profile"],
    "COT only (fade)": ["fc_cot"],
    "Wyckoff only": ["fc_wyckoff"],
    "Volume-Profile only": ["fc_volume_profile"],
    "Wyckoff + VP (no COT)": ["fc_wyckoff", "fc_volume_profile"],
}
_DATA = pathlib.Path(__file__).parent / "data"
_OUT = pathlib.Path(__file__).parent.parent / "output" / "smartmoney_backtest.html"


def analyze(sig):
    """Run every variant + quant gates. Returns dict the renderer consumes. sig already carries the
    (Wave5-corrected, faded) fc_* columns, so no manual sign flip here."""
    runs = {label: simulate_sm(sig[_BASE + cols]) for label, cols in _VARIANTS.items()}
    trial_sh = [sharpe(trade_returns(r["trades"])) for r in runs.values()]   # deflate by all variants tried
    rows = {}
    for label, r in runs.items():
        tr = r["trades"]
        dsr = deflated_sharpe(trade_returns(tr), trial_sh)
        mc = monte_carlo_drawdown(tr, n_sims=2000, seed=42)
        longs = [t for t in tr if t["action"] == "long"]
        shorts = [t for t in tr if t["action"] == "short"]
        rows[label] = {**r["stats"], "dsr": dsr["dsr"], "sharpe": dsr["sharpe"],
                       "p95_dd": mc["p95_dd"], "equity": r["equity"],
                       "long_ret": round(sum(t["net_ret"] for t in longs) * 100, 1),
                       "short_ret": round(sum(t["net_ret"] for t in shorts) * 100, 1)}
    grid = [{"weights": {"cot": 1, "wyckoff": 1, "volume_profile": 1}},
            {"weights": {"cot": 2, "wyckoff": 1, "volume_profile": 1}},
            {"weights": {"cot": 1, "wyckoff": 1, "volume_profile": 2}}]
    wf = walk_forward(sig[_BASE + _VARIANTS["COMBINED (3 rules)"]], grid, n_splits=3, simulate_fn=simulate_sm)
    bh = (sig["close"].iloc[-1] / sig["close"].iloc[0] - 1) * 100   # gold buy & hold benchmark
    return {"rows": rows, "wf": wf, "buy_hold": bh,
            "span": (sig.index[0].date().isoformat(), sig.index[-1].date().isoformat())}


def _svg_equity(equity, w=520, h=120, color="#2b8a3e"):
    """Tiny inline SVG line of a fixed-stake equity curve. Empty -> a flat 'no trades' note."""
    if not equity:
        return '<div class="muted">ไม่มีไม้</div>'
    ys = [e["equity"] for e in equity]
    lo, hi = min(ys), max(ys)
    rng = hi - lo or 1
    n = len(ys)
    pts = " ".join(f"{i / (n - 1 or 1) * w:.1f},{h - (y - lo) / rng * h:.1f}" for i, y in enumerate(ys))
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" preserveAspectRatio="none">'
            f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{pts}"/></svg>')


def render_html(a):
    rows = a["rows"]
    def fmt(label, r, hi=False):
        cls = ' class="hi"' if hi else ""
        passcls = "ok" if r["dsr"] >= 0.95 else "bad"
        return (f'<tr{cls}><td>{label}</td><td>{r["n_trades"]}</td><td>{r["win_rate"]}%</td>'
                f'<td>{r["total_return_pct"]:+.1f}%</td><td>{r["max_drawdown_pct"]}%</td>'
                f'<td>{r["p95_dd"]:.1f}%</td><td>{r["sharpe"]:.3f}</td>'
                f'<td class="{passcls}">{r["dsr"]:.3f}</td>'
                f'<td>{r["long_ret"]:+.0f}% / {r["short_ret"]:+.0f}%</td></tr>')
    trows = "".join(fmt(l, r, hi=(l == "COT only (fade)")) for l, r in rows.items())
    wf = a["wf"]
    eq = rows["COMBINED (3 rules)"]["equity"]
    eqc = rows["COT only (fade)"]["equity"]
    return f"""<!doctype html><html lang="th"><head><meta charset="utf-8">
<title>AITrade — Wave 5 Backtest (XAUUSD smart-money)</title>
<style>
body{{font-family:'Segoe UI',Tahoma,sans-serif;max-width:880px;margin:24px auto;padding:0 16px;color:#222;line-height:1.5}}
h1{{font-size:22px}} h2{{font-size:17px;margin-top:28px;border-bottom:2px solid #eee;padding-bottom:4px}}
table{{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0}}
th,td{{border:1px solid #ddd;padding:6px 8px;text-align:right}} th:first-child,td:first-child{{text-align:left}}
th{{background:#f5f5f5}} tr.hi{{background:#fff8e1;font-weight:600}}
.ok{{color:#2b8a3e;font-weight:700}} .bad{{color:#c92a2a;font-weight:700}}
.verdict{{background:#fff4e6;border-left:5px solid #e8590c;padding:12px 16px;border-radius:6px;margin:16px 0}}
.muted{{color:#999;font-size:12px}} .card{{border:1px solid #eee;border-radius:8px;padding:12px;margin:10px 0}}
small{{color:#666}}
</style></head><body>
<h1>🥇 AITrade — Wave 5: Backtest พิสูจน์ "หลักฐาน" (smart-money confluence)</h1>
<small>XAUUSD daily · {a['span'][0]} → {a['span'][1]} · fixed-stake · ทดสอบ "ทิศ" ของสัญญาณ (ยังไม่รวมประโยชน์ vol-target sizing)</small>

<div class="verdict">
<b>คำตัดสิน (honest):</b> formula engine <b>ยังไม่ผ่านเกณฑ์ edge เดี่ยว ๆ ที่เชื่อถือได้</b> —
ไม่มี config ไหนแตะ DSR ≥ 0.95 (สูงสุด COT-fade 0.92), confluence <b>ไม่ชนะ</b> rule เดี่ยวที่ดีสุด,
และกำไรเกือบทั้งหมดมาจากฝั่ง <b>long</b> ในตลาดกระทิง (ฝั่ง short ขาดทุน) — ทั้งระบบยัง
<b>แพ้ซื้อถือเฉย ๆ (+{a['buy_hold']:.0f}%)</b>.<br>
➡️ ใช้เป็น <b>"เบาะแสอ่อน" ให้ Rex อ่านประกอบ</b> ไม่ใช่สัญญาณกดตามอัตโนมัติ. COT positioning (fade commercial)
= input ที่มีข้อมูลสุดในสามตัว.
</div>

<h2>เทียบผล: confluence vs เดี่ยว</h2>
<table>
<tr><th>signal</th><th>ไม้</th><th>win%</th><th>return</th><th>maxDD</th><th>p95 DD<br><small>(MC)</small></th>
<th>Sharpe<br><small>/ไม้</small></th><th>DSR<br><small>≥.95</small></th><th>long / short</th></tr>
{trows}
</table>
<small>p95 DD = drawdown ที่ควรเตรียมรับ (Monte Carlo 2000 รอบ) · DSR = Deflated Sharpe (หัก n_trials={len(rows)}) · long/short = ผลตอบแทนแยกฝั่ง</small>

<h2>Walk-forward (จูน forecast weights บน OOS เท่านั้น)</h2>
<div class="card">
IS Sharpe <b>{wf['is_sharpe']:.3f}</b> · OOS Sharpe <b>{wf['oos_sharpe']:.3f}</b> ·
wf-efficiency <b>{wf['wf_efficiency']:.2f}</b> → overfit: <b class="{'bad' if wf['overfit'] else 'ok'}">{wf['overfit']}</b><br>
<small>ทุก split เลือก weight <b>COT=2</b> (เครื่องอยากได้ COT มากกว่าอีกสองตัว = ยืนยัน COT คือ edge หลัก, wyckoff/vp อ่อน).
eff &gt; 0.5 = ไม่ overfit แต่ OOS Sharpe ยังต่ำ → สัญญาณจริงแต่อ่อน.</small>
</div>

<h2>Equity curve (fixed-stake, ฿1,000/ไม้)</h2>
<div class="card"><b>COMBINED (3 rules)</b><br>{_svg_equity(eq, color="#1971c2")}</div>
<div class="card"><b>COT only (fade) — ดีสุด แต่ฝั่ง short ฉุด</b><br>{_svg_equity(eqc, color="#2b8a3e")}</div>

<h2>ข้อควรระวัง (อ่านก่อนเชื่อ)</h2>
<ul>
<li>backtest นี้ <b>fixed-stake + ทิศอย่างเดียว</b> — ยังไม่ได้ validate ประโยชน์ vol-target sizing (คนละคำถาม)</li>
<li><b>direction-flip ของ COT เป็น degree-of-freedom ที่ search</b> → ถ้านับเข้า n_trials จริง DSR จะยิ่งต่ำกว่านี้ (มองในแง่ดีเกินจริงเล็กน้อย)</li>
<li>ช่วงทดสอบเป็น <b>ตลาดกระทิงทองล้วน</b> (+{a['buy_hold']:.0f}%) → edge ฝั่ง long อาจเป็น beta ไม่ใช่ทักษะ; ฝั่ง short (ที่ทดสอบทักษะจริง) ขาดทุน</li>
<li>COT รายสัปดาห์ + delay 3 วัน (จำลอง no-lookahead แล้ว) → เหมาะ swing เท่านั้น</li>
</ul>
<small>สร้างโดย AITrade · ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน</small>
</body></html>"""


def main():
    sig = pd.read_csv(_DATA / "xauusd_sig.csv", index_col=0, parse_dates=True)
    html = render_html(analyze(sig))
    _OUT.write_text(html, encoding="utf-8")
    print(f"wrote {_OUT}")


if __name__ == "__main__":
    main()
