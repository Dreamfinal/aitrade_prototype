"""👁️ senses — gather_evidence (เลข) + render chart PNG หลาย TF (ตา) -> SensePacket.

reuse-only ยกเว้น render รูป: gather_evidence ให้ numbers, provider.fetch_ohlcv ให้แท่งดิบ.
render ด้วย mplfinance (candlestick) เซฟ PNG ให้ vision-Claude (strategy) อ่าน. out_dir/timeframes
ฉีดได้ (เทส). MT5 ปิด -> numbers จะมี key 'error' (evidence จัดให้), charts ที่ render ไม่ได้ -> ข้าม."""
import pathlib
import time

from smartmoney.evidence import gather_evidence
from data_provider.registry import get_provider
from body.types import SensePacket

# resolution code -> ป้ายอ่านง่ายบนรูป
_TF_LABEL = {"1": "M1", "5": "M5", "15": "M15", "60": "H1", "240": "H4", "1D": "D1"}


def _render(df, symbol, tf, out_dir):
    """candlestick PNG 1 รูป. คืน path (str) หรือ None ถ้า render ไม่ได้."""
    import mplfinance as mpf
    out = pathlib.Path(out_dir) / f"{symbol}_{tf}.png"
    df = df.tail(120).rename(columns=str.lower)      # mplfinance ต้องการ OHLCV ตัวพิมพ์ใหญ่หัว -> ใช้ index ตรง
    df.index.name = "Date"
    cols = {c: c.capitalize() for c in ("open", "high", "low", "close", "volume")}
    mpf.plot(df.rename(columns=cols), type="candle", volume=True, style="charles",
             title=f"{symbol} {_TF_LABEL.get(tf, tf)}", savefig=dict(fname=str(out), dpi=90))
    return str(out)


def sense(symbol="XAUUSDc", *, provider=None, out_dir=None, timeframes=("5", "60", "240")):
    """ตา+เลข 1 snapshot -> SensePacket. provider/out_dir/timeframes ฉีดได้ (เทส)."""
    provider = provider or get_provider("metals")
    out_dir = pathlib.Path(out_dir or (pathlib.Path(__file__).parent.parent / "output" / "charts"))
    out_dir.mkdir(parents=True, exist_ok=True)

    numbers = gather_evidence(symbol, provider=provider)

    charts = {}
    for tf in timeframes:
        df = provider.fetch_ohlcv(symbol, resolution=tf, count=300)
        if df is None or len(df) < 2:
            continue                                  # TF นี้ไม่มี data -> ข้าม (ไม่ raise)
        try:
            path = _render(df, symbol, tf, out_dir)
        except Exception:
            continue                                  # render พัง TF นี้ -> ข้าม, TF อื่น/numbers ยังได้
        if path:
            charts[tf] = path

    return SensePacket(
        symbol=symbol, ts=numbers.get("ts", int(time.time())), numbers=numbers, charts=charts)
