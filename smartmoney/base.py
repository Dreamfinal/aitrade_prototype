"""Carver-style forecast primitives. forecast เป็น float ใน [-20, 20]."""
from typing import Protocol
import pandas as pd

CAP = 20.0

class Rule(Protocol):
    name: str
    def forecast(self, df: pd.DataFrame) -> float: ...

def scale_forecast(raw: float, scalar: float) -> float:
    """ปรับ raw forecast ด้วย scalar (ตั้งให้ |forecast| เฉลี่ย ~10). ยังไม่ cap."""
    return float(raw) * float(scalar)

def cap_forecast(f: float, cap: float = CAP) -> float:
    """clamp ไป [-cap, cap]."""
    return float(max(-cap, min(cap, f)))
