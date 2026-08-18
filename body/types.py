"""3 types เชื่อม body 3 โมดูล. Signal reuse จาก smartmoney.sizing (ไม่ทำซ้ำ)."""
from dataclasses import dataclass, field


@dataclass
class SensePacket:
    """👁️ ตา+เลข → 🧠 สมอง. numbers = gather_evidence() เดิม; charts = {tf: png_path}."""
    symbol: str
    ts: int
    numbers: dict
    charts: dict          # {"M5": "...png", "H1": ..., "H4": ...}


@dataclass
class ExecResult:
    """✋ มือ → log. status: filled|rejected|unconfirmed|skipped|protected (D-36 #1: ไม้เปลือยที่ถูกปิด
    ทิ้งเพราะติด SL/TP ไม่ได้แม้ retry). reconciled = ตรงกับ positions_get."""
    status: str
    ticket: int | None
    fill_price: float | None
    slippage: float
    retcode: int
    reconciled: bool
    reasons: list = field(default_factory=list)
    sl_clamped_points: float = 0.0   # D-36 #2: _clamp_stops widened SL/TP by this many points (0 = untouched)
