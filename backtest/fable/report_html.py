"""backtest/fable/report_html.py — renders reports/fable_backtest.html from the run.py --all JSON
blob (reports/fable_backtest.json). Every number on the page is read out of that dict; nothing is
re-typed by hand (task-2 Boss-6 spec: "render จาก JSON ห้ามพิมพ์เลขมือ"). Stdlib string templating
only — no template engine / no new dependency (ponytail: this is a static report, not an app).
"""
import html
import json
import os


def _fmt(v, nd=3):
    if v is None:
        return "n/a"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float):
        return f"{v:+.{nd}f}" if v == v else "n/a"        # v==v is False for NaN
    return html.escape(str(v))


def _kv_table(d):
    rows = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{_fmt(v)}</td></tr>"
                   for k, v in d.items())
    return f"<table class='kv'>{rows}</table>"


def _sparkline(series, width=560, height=90, color="#2563eb"):
    """Minimal inline-SVG equity curve — no charting dependency."""
    if not series:
        return "<div class='muted'>no trades</div>"
    lo, hi = min(series), max(series)
    span = (hi - lo) or 1.0
    n = len(series)
    step = width / max(1, n - 1)
    pts = " ".join(f"{i * step:.1f},{height - (v - lo) / span * height:.1f}"
                   for i, v in enumerate(series))
    zero_y = height - (0 - lo) / span * height
    return (f"<svg viewBox='0 0 {width} {height}' class='spark' preserveAspectRatio='none'>"
           f"<line x1='0' y1='{zero_y:.1f}' x2='{width}' y2='{zero_y:.1f}' class='zero'/>"
           f"<polyline points='{pts}' fill='none' stroke='{color}' stroke-width='1.6'/>"
           f"</svg>")


def _card_html(card):
    if "1_vs_benchmark" not in card:                      # C — reduced benchmark-only card
        return f"""
        <section class='card'>
          <h3>{html.escape(card.get('strategy_id', '?'))}</h3>
          <p class='verdict na'>{html.escape(card.get('verdict', '?'))}</p>
          <h4>full-D1 window</h4>{_kv_table(card.get('full_window', {}).get('cfd', {}))}
          <h4>M15-matched window</h4>{_kv_table(card.get('matched_window', {}).get('cfd', {}))}
        </section>"""
    rows = "".join(
        f"<h4>{n}</h4>{_kv_table(card[k])}"
        for n, k in (("1 vs benchmark", "1_vs_benchmark"), ("2 overfitting", "2_overfitting"),
                    ("3 costs included", "3_costs_included"), ("4 max drawdown", "4_max_drawdown"),
                    ("6 sample size", "6_sample_size"), ("7 invalidation", "7_invalidation")))
    prov = "<br>".join(html.escape(p) for p in card.get("5_data_provenance", []))
    return f"""
    <section class='card'>
      <h3>{html.escape(card.get('strategy_id', '?'))}</h3>
      <p class='verdict {card.get('verdict', '').lower().replace('_', '')}'>verdict: {html.escape(card.get('verdict', '?'))}</p>
      <p class='muted'>{html.escape(card.get('verdict_reason', ''))}</p>
      {rows}
      <h4>5 data provenance</h4><p class='muted'>{prov}</p>
    </section>"""


def _boss6_rows(matrix):
    out = []
    for row in matrix:
        ic = row.get("ic")
        ic_txt = "n/a" if not ic else f"{_fmt(ic.get('ic'))} (n={ic.get('n', 0)})"
        dr = row.get("ablation_dR")
        dr_txt = ("n/a" if not dr else
                 "<br>".join(f"{html.escape(k)}: {_fmt(v)}R" for k, v in dr.items()))
        we_use = row.get("we_use") or row.get("na_reason") or row.get("proof") or ""
        out.append(f"<tr><td>{html.escape(row['family'])}</td>"
                   f"<td>{html.escape(we_use)}</td>"
                   f"<td>{html.escape(row.get('where', '—'))}</td>"
                   f"<td>{ic_txt}</td><td>{dr_txt}</td>"
                   f"<td>{html.escape(row.get('verdict', ''))}</td></tr>")
    return "".join(out)


_CSS = """
:root{color-scheme:light dark;--fg:#1a1a1a;--bg:#fff;--muted:#666;--border:#ddd;--card:#f7f7f9;}
@media (prefers-color-scheme:dark){:root{--fg:#e8e8e8;--bg:#111;--muted:#999;--border:#333;--card:#1c1c22;}}
body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;color:var(--fg);background:var(--bg);
  max-width:1100px;margin:0 auto;padding:24px;line-height:1.45;}
h1{font-size:1.4rem;} h2{font-size:1.15rem;margin-top:2.2rem;border-bottom:1px solid var(--border);
  padding-bottom:.3rem;} h3{margin-bottom:.2rem;} h4{margin:.8rem 0 .2rem;font-size:.85rem;
  color:var(--muted);text-transform:uppercase;letter-spacing:.03em;}
table.kv{width:100%;border-collapse:collapse;font-size:.85rem;margin-bottom:.4rem;}
table.kv th{text-align:left;color:var(--muted);font-weight:500;padding:2px 8px 2px 0;
  white-space:nowrap;vertical-align:top;}
table.kv td{padding:2px 0;word-break:break-word;}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;}
.card{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:14px 16px;}
.verdict{font-weight:700;} .verdict.withheld{color:#b45309;} .verdict.na{color:var(--muted);}
.verdict.nogo{color:#dc2626;} .verdict.go{color:#16a34a;}
.muted{color:var(--muted);font-size:.8rem;}
.spark{width:100%;height:90px;background:var(--card);border:1px solid var(--border);border-radius:6px;}
.spark .zero{stroke:var(--muted);stroke-dasharray:3,3;}
table.matrix{width:100%;border-collapse:collapse;font-size:.82rem;}
table.matrix th,table.matrix td{border:1px solid var(--border);padding:6px 8px;text-align:left;
  vertical-align:top;}
table.matrix th{background:var(--card);}
.banner{background:#fef3c7;color:#78350f;border:1px solid #fde68a;border-radius:6px;
  padding:10px 14px;margin:14px 0;}
@media (prefers-color-scheme:dark){.banner{background:#3a2f10;color:#fde68a;border-color:#5c4a12;}}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px;}
"""


def render(report):
    banner = (f"<div class='banner'>⚠ {html.escape(report.get('note', ''))} "
             f"generated {html.escape(report.get('generated_at', ''))} · "
             f"n_trials_total={report.get('n_trials_total', 0)}</div>")

    e_cards = [report["cards"][k] for k in ("E_swap", "E_noswap") if k in report["cards"]]
    cards_html = "".join(_card_html(c) for c in
                         (report["cards"]["A"], report["cards"]["B"],
                          report["cards"]["D"], report["cards"]["C"], *e_cards))

    scan_rows = "".join(
        f"<tr><td>{s}</td><td>{html.escape(json.dumps(r['params']))}</td>"
        f"<td>{_fmt(r['sharpe'])}</td><td>{r['n_trades']}</td>"
        f"<td>{_fmt(r['expectancy_R'], 4)}</td><td>{_fmt(r['dsr'])}</td></tr>"
        for s in ("A", "D") for r in report["scan"][s])

    ablation_rows = "".join(
        f"<tr><td>{html.escape(name)}</td><td>{v['rep']['metrics']['n_trades']}</td>"
        f"<td>{_fmt(v['rep']['sharpe'])}</td>"
        f"<td>{_fmt(v['rep']['metrics']['expectancy_R'], 4)}</td>"
        f"<td>{_fmt(v['rep']['dsr']['dsr'])}</td></tr>"
        for name, v in report["ablation"].items())

    curves = report.get("equity_curves", {})
    curves_html = "".join(
        f"<div><h4>{k} equity (cum R)</h4>{_sparkline(v)}</div>"
        for k, v in curves.items())

    rvd = report["raw_vs_disciplined"]
    rvd_html = f"""
    <p class='muted'>{html.escape(rvd['note'])}</p>
    <table class='kv'>
      <tr><th>A Δexpectancy_R (raw − disciplined)</th><td>{_fmt(rvd['A']['delta_expectancy_R'], 4)}</td></tr>
      <tr><th>D Δexpectancy_R (raw − disciplined)</th><td>{_fmt(rvd['D']['delta_expectancy_R'], 4)}</td></tr>
    </table>"""

    trend = report["trend_proxy"]
    trend_html = f"""
    <table class='kv'>
      <tr><th>trend-proxy return (M15 window)</th><td>{_fmt(trend['window_return_pct'], 2)}%</td></tr>
      <tr><th>trend-proxy return (full D1)</th><td>{_fmt(trend['full_return_pct'], 2)}%</td></tr>
      <tr><th>corr(A daily R, trend-proxy daily ret)</th>
          <td>{_fmt(trend['corr_A'].get('corr'))} (n={trend['corr_A']['n']})</td></tr>
      <tr><th>corr(D daily R, trend-proxy daily ret)</th>
          <td>{_fmt(trend['corr_D'].get('corr'))} (n={trend['corr_D']['n']})</td></tr>
    </table>"""

    return f"""<!doctype html><html lang="th"><head><meta charset="utf-8">
<title>Fable F2 — Backtest Audit (A/B/C/D)</title>
<style>{_CSS}</style></head><body>
<h1>Fable F2 — Backtest Audit (A/B/C/D)</h1>
{banner}

<h2>Audit cards</h2>
<div class="cards">{cards_html}</div>

<h2>Equity curves (best combo)</h2>
<div class="grid2">{curves_html}</div>

<h2>Scan — every A/D combo (task-2 §A: all logged, win or lose)</h2>
<table class="matrix"><tr><th>strategy</th><th>params</th><th>sharpe</th><th>n_trades</th>
<th>expectancy_R</th><th>dsr</th></tr>{scan_rows}</table>

<h2>Boss-6 ablation (6 arms)</h2>
<table class="matrix"><tr><th>arm</th><th>n_trades</th><th>sharpe</th>
<th>expectancy_R</th><th>dsr</th></tr>{ablation_rows}</table>

<h2>Raw vs disciplined</h2>
{rvd_html}

<h2>2nd benchmark — naive trend-proxy (close&gt;MA200)</h2>
{trend_html}

<h2>Boss-6 Coverage Matrix</h2>
<table class="matrix">
<tr><th>family</th><th>เราใช้อะไร</th><th>อยู่ไหนในระบบ</th><th>IC</th>
<th>ablation ΔR</th><th>verdict</th></tr>
{_boss6_rows(report["boss6_matrix"])}
</table>

<p class="muted">Rendered entirely from reports/fable_backtest.json — no hand-typed numbers.</p>
</body></html>"""


def write(report, out_path):
    html_str = render(report)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_str)
    return out_path


if __name__ == "__main__":
    import sys
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "reports", "fable_backtest.json")
    with open(src, encoding="utf-8") as f:
        data = json.load(f)
    out = write(data, os.path.join(os.path.dirname(src), "fable_backtest.html"))
    print("WROTE", out)
