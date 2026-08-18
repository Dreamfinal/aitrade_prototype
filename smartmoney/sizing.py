"""Carver sizing engine (ชั้น 4): combined forecast (±20) + OHLCV -> concrete Signal.

แปลง conviction เป็นไม้จริง: gate ที่ threshold (weak/conflicting -> flat) → direction จากเครื่องหมาย
→ conviction scale (|forecast|/10, cap 2x ตาม Carver) คูณ vol-target size → SL/target จาก ATR×k.
ไม่คิด vol-target/ATR เอง — reuse analysis.risk.vol_target_size + analysis.indicators._atr.
Pure: ไม่มี net/clock/LLM, ทุกตัวเลขมาจากสูตร."""
import math
from dataclasses import dataclass

from analysis.indicators import _atr
from analysis.risk import vol_target_size


@dataclass
class Signal:
    action: str   # 'long' | 'short' | 'flat'
    size: float   # position size in units (>=0)
    entry: float
    sl: float
    target: float
    rr: float     # reward/risk ratio


def _flat(entry: float = 0.0) -> Signal:
    return Signal("flat", 0.0, entry, entry, entry, 0.0)


def to_signal(combined: float, df, *, equity: float = 10_000.0,
              threshold: float = 2.0, atr_k: float = 2.0, rr: float = 2.0,
              target_vol_pct: float = 0.10) -> Signal:
    """รวม forecast (±20) + OHLCV -> Signal. flat เมื่อ data ไม่พอ / atr<=0 / |forecast|<threshold / size<=0."""
    # ponytail: equity default fixed 10k — Wave 7 order layer จะป้อน equity จริงจาก broker
    if df is None or len(df) < 2:
        return _flat()

    entry = float(df["close"].iloc[-1])

    atr = float(_atr(df["high"], df["low"], df["close"]).iloc[-1])
    if not math.isfinite(atr) or atr <= 0:
        return _flat(entry)   # ไม่มี volatility -> size ไม่ได้

    if abs(combined) < threshold:
        return _flat(entry)   # weak/conflicting conviction -> อยู่นอกตลาด

    action = "long" if combined > 0 else "short"
    scale = min(abs(combined) / 10.0, 2.0)   # Carver: avg |forecast|=10 -> full size, ±20 -> 2x
    size = vol_target_size(equity, atr, entry, target_vol_pct) * scale
    if not size > 0:
        return _flat(entry)   # size ไม่ได้ (equity<=0 / atr ใหญ่จน round เป็น 0) -> flat ไม่ใช่ไม้ size 0

    stop = atr_k * atr
    if action == "long":
        sl = entry - stop
        target = entry + rr * stop
    else:
        sl = entry + stop
        target = entry - rr * stop

    rr_actual = abs(target - entry) / abs(entry - sl)
    return Signal(action, size, entry, sl, target, rr_actual)
