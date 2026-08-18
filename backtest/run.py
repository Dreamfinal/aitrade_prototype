"""backtest/run.py — fetch tf=240 OHLCV per coin, run the engine, write a standalone HTML report.

The only network/IO layer here; engine.py stays pure. Equity curve is an inline SVG (no chart
lib, no server) so the report is a double-click-to-open file. CLI: python -m backtest.run
"""
import html
import pathlib
import time
import webbrowser

from config import DISCLAIMER, WATCHLIST
from analysis import indicators
from backtest import engine

OUT_PATH = pathlib.Path(__file__).parent.parent / "output" / "backtest_report.html"
TF = "240"   # 4-hour bars (owner choice 2026-06-25): more signals -> denser statistics


def _fetch_ind_df(coin, resolution=TF):
    """Live OHLCV -> cleaned df + indicator columns. None on no-data (report shows it honestly)."""
    from data_provider.bitkub import fetch_ohlcv
    df = fetch_ohlcv(coin, resolution=resolution)
    if df is None or len(df) == 0:
        return None
    df = df[~df.index.duplicated(keep="last")].sort_index()   # same clean as server._clean_ohlcv_df
    return indicators.compute(df)


def run(coins=None, *, fetch=_fetch_ind_df, allow_situations=None, entry_trigger=None):
    """Run the backtest per coin + a merged portfolio view. Returns (per_coin, combined).
    allow_situations / entry_trigger: passed through to engine.simulate (defaults = raw signal)."""
    coins = coins or WATCHLIST
    per_coin, all_trades = {}, []
    for coin in coins:
        ind_df = fetch(coin)
        if ind_df is None:
            per_coin[coin] = None
            continue
        res = engine.simulate(ind_df, allow_situations=allow_situations, entry_trigger=entry_trigger)
        per_coin[coin] = res
        all_trades.extend(res["trades"])
    combined = {"stats": engine.stats(all_trades), "equity": engine.equity_curve(all_trades)}
    return per_coin, combined


# ── rendering (standalone HTML, inline CSS + SVG equity curve) ────────────────
def _pnl_span(pct):
    up = pct >= 0
    color = "#15a34a" if up else "#dc2626"
    return f'<span style="color:{color};font-weight:800">{"+" if up else ""}{pct:,.2f}%</span>'


def _equity_svg(equity, w=720, h=220):
    """Cumulative-equity line as an inline SVG polyline (green up / red down vs start)."""
    if len(equity) < 2:
        return '<p class="muted">ยังไม่มีเทรดพอจะวาดกราฟ</p>'
    vals = [e["equity"] for e in equity]
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1
    pad = 12
    pts = " ".join(
        f"{pad + i / (len(vals) - 1) * (w - 2 * pad):.1f},"
        f"{pad + (1 - (v - lo) / rng) * (h - 2 * pad):.1f}"
        for i, v in enumerate(vals)
    )
    up = vals[-1] >= vals[0]
    stroke = "#15a34a" if up else "#dc2626"
    # dashed reference line at the starting equity
    start = vals[0]
    y0 = pad + (1 - (start - lo) / rng) * (h - 2 * pad)
    return (
        f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px;height:auto;'
        f'border:1px solid #e5e7eb;border-radius:8px;background:#fff">'
        f'<line x1="{pad}" y1="{y0:.1f}" x2="{w - pad}" y2="{y0:.1f}" stroke="#cbd5e1" '
        f'stroke-width="1" stroke-dasharray="4 4"/>'
        f'<polyline fill="none" stroke="{stroke}" stroke-width="2" points="{pts}"/></svg>'
    )


def _coin_rows(per_coin):
    rows = ""
    for coin, res in per_coin.items():
        if res is None:
            rows += f'<tr><td>{coin}</td><td colspan="5" class="muted">ดึงข้อมูลไม่ได้</td></tr>'
            continue
        s = res["stats"]
        if not s["n_trades"]:
            rows += f'<tr><td>{coin}</td><td colspan="5" class="muted">ไม่มีสัญญาณเข้าเทรดในช่วงนี้</td></tr>'
            continue
        rows += (
            f'<tr><td><b>{coin}</b></td>'
            f'<td>{s["n_trades"]}</td>'
            f'<td>{s["win_rate"]:.0f}%</td>'
            f'<td>{_pnl_span(s["total_return_pct"])}</td>'
            f'<td>{s["avg_rr"]}</td>'
            f'<td>-{s["max_drawdown_pct"]:.1f}%</td></tr>'
        )
    return rows


def render_report(per_coin, combined, now, strategy_label="สัญญาณดิบ (ไม่กรอง)",
                  timeframe_label="ราย 4 ชม.", benchmark_pnl=None):
    """Full standalone HTML report (no server, no chart lib). benchmark_pnl: buy&hold P&L to
    compare against (None -> hide)."""
    c = combined["stats"]
    n_coins = sum(1 for r in per_coin.values() if r and r["stats"]["n_trades"])
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(now))
    bench = ("" if benchmark_pnl is None else
             f'<span>เทียบ "ซื้อถือเฉย ๆ" (buy&amp;hold): <b>฿{benchmark_pnl:,.0f}</b></span>')
    return f"""<!doctype html><html lang="th"><head><meta charset="utf-8">
<title>AITrade — Backtest</title><style>
body{{font-family:'Segoe UI',sans-serif;max-width:820px;margin:1.5rem auto;padding:0 1rem;color:#17262f}}
h1{{font-size:1.3rem;margin:.2rem 0}}.muted{{color:#687b84}}
.hero{{font-size:2.1rem;font-weight:900;margin:.3rem 0}}
.kpis{{display:flex;flex-wrap:wrap;gap:.4rem 1.8rem;margin:.5rem 0 1rem;font-size:.95rem}}
.kpis b{{font-variant-numeric:tabular-nums}}
table{{width:100%;border-collapse:collapse;font-size:.92rem}}
th,td{{text-align:left;padding:.45rem .6rem;border-bottom:1px solid #eef2f4;font-variant-numeric:tabular-nums}}
th{{color:#687b84;font-size:.78rem;text-transform:uppercase;letter-spacing:.03em}}
.note{{font-size:.8rem;color:#687b84;line-height:1.6;margin-top:1.2rem;border-top:1px solid #eef2f4;padding-top:.6rem}}
</style></head><body>
<h1>AITrade — ผลทดสอบย้อนหลัง (Backtest)</h1>
<p class="muted">กลยุทธ์: <b>{html.escape(strategy_label)}</b> · {html.escape(timeframe_label)} · {n_coins} เหรียญที่มีสัญญาณ · รัน {when}</p>
<div class="hero">{_pnl_span(c["total_return_pct"])}</div>
<div class="kpis">
  <span>กำไร/ขาดทุนสุทธิ: <b>฿{c["net_pnl"]:,.0f}</b> <span class="muted">(ไม้ละ ฿{int(engine.DEFAULT_STAKE):,})</span></span>
  {bench}
  <span>จำนวนเทรด: <b>{c["n_trades"]}</b></span>
  <span>ชนะ: <b>{c["win_rate"]:.0f}%</b></span>
  <span>RR เฉลี่ย: <b>{c["avg_rr"]}</b></span>
  <span>เงินหดมากสุด (drawdown): <b style="color:#dc2626">-{c["max_drawdown_pct"]:.1f}%</b></span>
</div>
{_equity_svg(combined["equity"])}
<table><thead><tr><th>เหรียญ</th><th>เทรด</th><th>ชนะ</th><th>กำไรสุทธิ</th><th>RR เฉลี่ย</th><th>Drawdown</th></tr></thead>
<tbody>{_coin_rows(per_coin)}</tbody></table>
<p class="note">💸 ทุกตัวเลขคิดรวมค่าธรรมเนียมเทรด Bitkub 0.25% ต่อครั้ง (ซื้อ+ขาย) แล้ว — เป็นกำไรสุทธิ ·
equity curve = สมมติลงทุนไม้ละเท่ากันคงที่ (฿{int(engine.DEFAULT_STAKE):,}) สะสมตามเวลา<br>
⚠️ {html.escape(DISCLAIMER)} · ผลในอดีตไม่การันตีผลในอนาคต · ไม่จำลอง slippage/สภาพคล่อง</p>
</body></html>"""


def main():
    per_coin, combined = run()
    OUT_PATH.write_text(render_report(per_coin, combined, time.time()), encoding="utf-8")
    print(f"wrote {OUT_PATH}")
    try:
        webbrowser.open(OUT_PATH.as_uri())
    except Exception:
        pass


if __name__ == "__main__":
    main()
