import io

import pandas as pd
import pytest
from smartmoney.rules import cot as cot_mod
from smartmoney.rules.cot import cot_index, CotRule, fetch_cot_net
from tests._fixtures_cot import sample_net_positions


def test_fetch_cot_net_rejects_bad_follow():
    # follow ผิด -> ValueError ก่อนยิงเน็ต (ไม่แตะ network)
    with pytest.raises(ValueError):
        fetch_cot_net("garbage")


def test_fetch_cot_net_returns_recent_oldest_first(monkeypatch):
    # บั๊ก Wave5: query เดิม ASC+limit ดึงข้อมูล "เก่าสุด" (1986). แก้เป็น DESC แล้ว sort ascending
    # -> series เรียงเก่า->ใหม่ (ค่าล่าสุดอยู่ท้าย) เพื่อ cot_index().tail() เห็นข้อมูลปัจจุบันจริง
    csv = (b"report_date_as_yyyy_mm_dd,comm_positions_long_all,comm_positions_short_all\n"
           b"2026-06-23,300,100\n2026-06-16,250,100\n")  # DESC จาก API (ใหม่ก่อน)

    class _Resp:
        def read(self): return csv
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(cot_mod, "urlopen", lambda *a, **k: _Resp())
    net = fetch_cot_net("commercial")
    assert list(net) == [150.0, 200.0]   # เก่า(250-100) ก่อน, ใหม่(300-100) ท้าย

def test_cot_index_at_max_is_100():
    # ค่าล่าสุด (100) = max ในกรอบ -> index = 100
    assert cot_index(sample_net_positions()) == pytest.approx(100.0)

def test_cot_index_at_min_is_0():
    s = sample_net_positions().iloc[::-1].reset_index(drop=True)  # ล่าสุด = -50 = min
    assert cot_index(s) == pytest.approx(0.0)

def test_cot_index_midpoint():
    s = pd.Series([0.0, 100.0, 50.0])  # ล่าสุด 50 อยู่กึ่งกลาง 0..100 -> 50
    assert cot_index(s) == pytest.approx(50.0)

def test_cotrule_commercial_is_contrarian_fade():
    # Wave5 backtest: commercials = ผู้ผลิตทอง hedge short -> สุดขั้วเขา = contrarian
    # index 100 (commercial long สุด) -> FADE -> forecast ลบแรง (bearish)
    rule = CotRule(follow="commercial")
    assert -20.0 <= rule._forecast_from_index(100.0) <= -15.0
    # index 0 (commercial short สุด) -> FADE -> บวกแรง (bullish)
    assert 15.0 <= rule._forecast_from_index(0.0) <= 20.0

def test_cotrule_noncommercial_follows_trend():
    # noncommercials = speculators สายเทรนด์ -> ตาม (ไม่ fade): index 100 -> บวก
    rule = CotRule(follow="noncommercial")
    assert 15.0 <= rule._forecast_from_index(100.0) <= 20.0

def test_cotrule_neutral_near_zero():
    rule = CotRule(follow="commercial")
    assert abs(rule._forecast_from_index(50.0)) < 2.0

def test_cotrule_output_always_capped():
    rule = CotRule(follow="commercial")
    assert -20.0 <= rule._forecast_from_index(120.0) <= 20.0
