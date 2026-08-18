"""DB-PORT: portfolio panel — pnl math + honest empty + back-compat (panel เป็น opt-in) +
live valuation (compute_portfolio prices holdings at the chart's own feed)."""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "output"))
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from dashboard import _portfolio_block, render_dashboard


def test_gain_shows_positive_pct():
    h = _portfolio_block({"total_thb": 12000, "baseline_thb": 10000, "cash_thb": 0, "holdings": []})
    assert "+20.00%" in h and "พอร์ตโต" in h and "▲" in h


def test_loss_shows_negative():
    h = _portfolio_block({"total_thb": 9000, "baseline_thb": 10000, "cash_thb": 0, "holdings": []})
    assert "-10.00%" in h and "พอร์ตขาดทุน" in h and "▼" in h


def test_no_baseline_is_honest_not_div0():
    for base in (None, 0):
        h = _portfolio_block({"total_thb": 10500, "baseline_thb": base, "cash_thb": 0})
        assert "ยังไม่ได้ตั้งทุนตั้งต้น" in h


def test_none_renders_nothing():
    assert _portfolio_block(None) == ""


def test_render_dashboard_omits_panel_by_default():
    # back-compat: เดิม server เรียกไม่มี portfolio -> ต้องไม่มี panel โผล่ (slot ว่าง)
    assert 'class="portfolio"' not in render_dashboard({}, 0)


def _candle(close):
    return [{"time": 0, "open": close, "high": close, "low": close, "close": close, "volume": 0}]


def test_compute_values_holdings_at_live_price(monkeypatch, tmp_path):
    import server
    monkeypatch.setattr(server, "FETCH_OHLCV", lambda coin, **k: _candle(100.0))
    monkeypatch.setattr(server, "_HOLDINGS_PATH", tmp_path / "h.json")
    monkeypatch.setattr(server, "_BASELINE_PATH", tmp_path / "b.json")
    (tmp_path / "h.json").write_text(json.dumps({"cash_thb": 50, "holdings": [{"coin": "BTC", "amount": 2}]}), encoding="utf-8")
    pf = server.compute_portfolio()
    assert pf["holdings"][0]["value_thb"] == 200      # 2 * live 100
    assert pf["total_thb"] == 250                     # + 50 cash
    assert pf["baseline_thb"] == 250                  # set on first view


def test_no_price_is_blank_not_fake_zero(monkeypatch, tmp_path):
    import server
    monkeypatch.setattr(server, "FETCH_OHLCV", lambda coin, **k: [])   # provider down
    monkeypatch.setattr(server, "_HOLDINGS_PATH", tmp_path / "h.json")
    monkeypatch.setattr(server, "_BASELINE_PATH", tmp_path / "b.json")
    (tmp_path / "h.json").write_text(json.dumps({"cash_thb": 0, "holdings": [{"coin": "BTC", "amount": 2}]}), encoding="utf-8")
    pf = server.compute_portfolio()
    assert pf["holdings"][0]["value_thb"] is None and pf["total_thb"] == 0


def test_no_holdings_file_returns_none(monkeypatch, tmp_path):
    import server
    monkeypatch.setattr(server, "_HOLDINGS_PATH", tmp_path / "nope.json")
    assert server.compute_portfolio() is None


def test_fee_disclosure_always_in_footer():
    # B: fee disclosure shows on every page (footer), no click/modal needed — even with no coins
    assert "ค่าธรรมเนียมเทรด Bitkub 0.25%" in render_dashboard({}, 0)
