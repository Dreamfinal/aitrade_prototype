import pandas as pd

from body.senses import sense
from body.types import SensePacket


class FakeProvider:
    """fetch_ohlcv คืน df สังเคราะห์; gather_evidence ฉีด provider ตัวนี้ได้."""
    def fetch_ohlcv(self, symbol, resolution="1D", count=300):
        idx = pd.date_range("2026-06-01", periods=60, freq="h")
        base = 4000.0
        return pd.DataFrame({
            "open": [base + i for i in range(60)],
            "high": [base + i + 2 for i in range(60)],
            "low": [base + i - 2 for i in range(60)],
            "close": [base + i + 1 for i in range(60)],
            "volume": [100 + i for i in range(60)],
        }, index=idx)


def test_sense_returns_packet_with_numbers_and_charts(tmp_path):
    p = sense("XAUUSD", provider=FakeProvider(), out_dir=tmp_path, timeframes=("60", "240"))
    assert isinstance(p, SensePacket)
    assert p.symbol == "XAUUSD"
    assert "price" in p.numbers                       # numbers = gather_evidence()
    assert set(p.charts) == {"60", "240"}
    for path in p.charts.values():
        assert (tmp_path / path.split("/")[-1]).exists() or __import__("os").path.exists(path)


def test_sense_chart_files_are_nonempty_png(tmp_path):
    p = sense("XAUUSD", provider=FakeProvider(), out_dir=tmp_path, timeframes=("60",))
    png = list(tmp_path.glob("*.png"))
    assert png and png[0].stat().st_size > 0


def test_sense_skips_tf_when_render_fails(tmp_path, monkeypatch):
    """render พัง 1 TF ต้องไม่ทำทั้ง sense() ล้ม — ข้าม TF นั้น, numbers ยังอยู่ (รันไม่มีคนเฝ้าบน VPS)."""
    import body.senses as senses_mod
    def boom(*a, **k):
        raise RuntimeError("render boom")
    monkeypatch.setattr(senses_mod, "_render", boom)
    p = sense("XAUUSD", provider=FakeProvider(), out_dir=tmp_path, timeframes=("60", "240"))
    assert p.charts == {}
    assert "price" in p.numbers
