"""เช็ค logic การนับ EPS streak — ตัวเลข NVDA จริงจาก yfinance (probe 2026-07-11)."""

import pytest

from stocks.scanner import streak_from_eps

# NVDA Reported EPS เรียงใหม่→เก่า (ของจริง)
#   2026-05 2026-02 2025-11 2025-08 2025-05 2025-02 2024-11 2024-08
NVDA = [1.87, 1.62, 1.30, 1.05, 0.81, 0.89, 0.81, 0.68]


def test_nvda_passes_yoy_streak():
    r = streak_from_eps(NVDA)
    assert r["eps_pass"] is True
    # 1.87 vs 0.81 = +131% | 1.62 vs 0.89 = +82% | 1.30 vs 0.81 = +60%
    assert r["yoy"] == [130.9, 82.0, 60.5]


def test_nvda_fails_qoq_streak():
    """NVDA (หุ้นโตแรงสุดในตลาด) ยังไม่ผ่าน QoQ 25% x3 — พิสูจน์ว่า YoY คือตัวตัดสินที่ถูก"""
    r = streak_from_eps(NVDA)
    assert not all(g > 25 for g in r["qoq"])


def test_negative_prev_eps_does_not_pass():
    """บริษัทที่เคยขาดทุน (prev <= 0) → % ไม่มีความหมาย ต้องไม่ผ่าน ไม่ใช่ ZeroDivisionError"""
    eps = [1.0, 1.0, 1.0, 1.0, -0.5, -0.5, -0.5, -0.5]
    r = streak_from_eps(eps)
    assert r["eps_pass"] is False
    assert r["yoy"] == [None, None, None]


def test_not_enough_history_returns_none():
    assert streak_from_eps([1.0, 0.9, 0.8]) is None


@pytest.mark.network
def test_nvda_live_still_passes():
    """เช็คของจริง — ถ้า Yahoo เปลี่ยนหน้า scrape นี้จะแดง"""
    from stocks.scanner import eps_streak

    r = eps_streak("NVDA")
    assert r is not None, "ดึง EPS NVDA ไม่ได้ — Yahoo อาจเปลี่ยนโครง"
    assert r["eps_pass"] is True
