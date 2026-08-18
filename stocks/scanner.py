"""Scanner — กรองหุ้นตามสูตรของ owner:

    ราคาเหนือ MA200  +  volume พุ่งกว่าค่าเฉลี่ย 50 วัน 1.5 เท่า  +  EPS โต >25% ติด 3 ไตรมาส

ข้อมูลทั้งหมดมาจาก yfinance — ฟรี ไม่ต้องมี API key.
ตัดสินผ่าน/ไม่ผ่านด้วย YoY (มาตรฐาน CANSLIM ตัว C); QoQ แสดงคู่ไว้ดูโมเมนตัม.
"""

import json
import time
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

warnings.filterwarnings("ignore", category=FutureWarning)

MA_WINDOW = 200
VOL_WINDOW = 50
VOL_SURGE = 1.5
VOL_LOOKBACK = 5  # ปุ่มปรับ: มองหา volume surge ย้อนหลังกี่วัน
EPS_GROWTH = 0.25
EPS_STREAK = 3

# ── ทำไม VOL_LOOKBACK ถึงไม่ใช่ 1 ────────────────────────────────────────────
# วัดวอลุ่มพุ่ง "วันเดียว" ทำให้ผลขึ้นกับว่ากดรันวันไหน — วัดจริง 2026-07-10:
# median vol_ratio ทั้ง S&P = 0.62x (วันวอลุ่มบางทั้งตลาด) → ผ่านเกณฑ์ 1.5x แค่ 3/503 ตัว
# มองย้อน 5 วัน = จับ breakout ที่เพิ่งเกิดได้ (แนวทาง O'Neil/Minervini)
# ตั้ง VOL_LOOKBACK = 1 ถ้าอยากได้ "พุ่งวันนี้เท่านั้น" ตามสูตรดั้งเดิม

# Yahoo rate-limit get_earnings_dates() (เป็น scrape ไม่ใช่ API) → ยิงรัวไม่ได้
# EPS เปลี่ยนไตรมาสละครั้ง → cache 7 วันปลอดภัยเหลือเฟือ
_CACHE = Path(__file__).parent.parent / "output" / ".eps_cache.json"
_CACHE_DAYS = 7
_FETCH_DELAY = 1.5  # วินาที ระหว่างการยิงแต่ละ ticker (Yahoo throttle ที่ 0.5s — วัดมาแล้ว)


def _load_cache() -> dict:
    if _CACHE.exists():
        return json.loads(_CACHE.read_text())
    return {}


def _save_cache(cache: dict) -> None:
    _CACHE.parent.mkdir(exist_ok=True)
    _CACHE.write_text(json.dumps(cache))


def price_filter(tickers: list[str], period: str = "2y") -> pd.DataFrame:
    """ด่านที่ 1 — MA200 + volume surge. ดึงราคาเป็นก้อนเดียว (batch) จบใน request เดียว."""
    data = yf.download(tickers, period=period, auto_adjust=True, progress=False, threads=True)
    close, volume = data["Close"], data["Volume"]

    ma200 = close.rolling(MA_WINDOW).mean().iloc[-1]
    avg_vol = volume.rolling(VOL_WINDOW).mean()
    last_close = close.iloc[-1]

    # วอลุ่มพุ่งสูงสุดใน VOL_LOOKBACK วันล่าสุด (เทียบค่าเฉลี่ย 50 วัน ณ วันนั้น ๆ)
    peak_ratio = (volume / avg_vol).iloc[-VOL_LOOKBACK:].max()

    df = pd.DataFrame(
        {
            "close": last_close,
            "ma200": ma200,
            "above_ma200": last_close > ma200,
            "vol_ratio": peak_ratio,
            "vol_surge": peak_ratio > VOL_SURGE,
        }
    ).dropna()
    return df[df["above_ma200"] & df["vol_surge"]]


def _growth(cur: float, prev: float) -> float | None:
    # ponytail: prev <= 0 (ขาดทุน/เท่าทุน) → % ไม่มีความหมาย ตีเป็น None = ไม่ผ่าน
    # ทำให้พลาดหุ้น turnaround (ขาดทุน→กำไร) ซึ่งเป็น setup ที่ดีอีกแบบ — แยกเป็นตัวกรองต่างหากถ้าอยากได้
    if prev is None or prev <= 0:
        return None
    return (cur - prev) / prev


def streak_from_eps(eps: list[float]) -> dict | None:
    """นับ streak จาก EPS ที่เรียง **ใหม่→เก่า**. pure function — เทสต์ได้ไม่ต้องต่อเน็ต.

    YoY = เทียบไตรมาสเดียวกันปีก่อน (eps[i] vs eps[i+4]) ← ตัวตัดสิน
    QoQ = เทียบไตรมาสก่อนหน้า (eps[i] vs eps[i+1])       ← แสดงคู่ไว้ดูโมเมนตัม
    """
    if len(eps) < EPS_STREAK + 4:  # YoY ของไตรมาสที่ 3 ย้อนหลัง ต้องเทียบกับ eps[6]
        return None

    yoy = [_growth(eps[i], eps[i + 4]) for i in range(EPS_STREAK)]
    qoq = [_growth(eps[i], eps[i + 1]) for i in range(EPS_STREAK)]

    return {
        "eps_pass": all(g is not None and g > EPS_GROWTH for g in yoy),
        "yoy": [None if g is None else round(g * 100, 1) for g in yoy],
        "qoq": [None if g is None else round(g * 100, 1) for g in qoq],
    }


def fetch_eps(ticker: str, cache: dict) -> list[float] | None:
    """ดึง EPS ย้อนหลัง (ใหม่→เก่า) พร้อม cache 7 วัน.

    ต้องใช้ get_earnings_dates() ไม่ใช่ quarterly_income_stmt
    (income_stmt ให้แค่ 5 ไตรมาส แต่ YoY 3 ไตรมาสต้องใช้ 7)
    """
    hit = cache.get(ticker)
    if hit and datetime.fromisoformat(hit["ts"]) > datetime.now(timezone.utc) - timedelta(days=_CACHE_DAYS):
        return hit["eps"]

    for attempt in range(3):
        try:
            ed = yf.Ticker(ticker).get_earnings_dates(limit=40)
        except Exception:
            ed = None
        # โดน throttle → Yahoo คืนค่าว่าง ไม่ throw exception → ต้องถือว่าค่าว่าง = retryable
        if ed is not None and not ed.empty and "Reported EPS" in ed:
            eps = ed["Reported EPS"].dropna().sort_index(ascending=False).tolist()
            cache[ticker] = {"ts": datetime.now(timezone.utc).isoformat(), "eps": eps}
            time.sleep(_FETCH_DELAY)
            return eps
        time.sleep(5 * 2**attempt)  # ถอย 5s, 10s, 20s
    print(f"    ⚠️  {ticker}: ดึง EPS ไม่ได้ (throttle/ไม่มีข้อมูล) — ข้าม")
    return None


def eps_streak(ticker: str, cache: dict | None = None) -> dict | None:
    """ด่านที่ 2 — EPS โตติดกัน 3 ไตรมาส. คืน None ถ้าข้อมูลไม่พอ."""
    cache = _load_cache() if cache is None else cache
    eps = fetch_eps(ticker, cache)
    if eps is None:
        return None
    result = streak_from_eps(eps)
    return None if result is None else {"ticker": ticker, **result}


def scan(tickers: list[str]) -> pd.DataFrame:
    """สแกนครบทั้ง 2 ด่าน คืนเฉพาะตัวที่ผ่านทั้งหมด."""
    survivors = price_filter(tickers)
    print(f"  ด่าน 1 (MA200 + vol surge): {len(tickers)} → {len(survivors)} ตัว")

    cache = _load_cache()
    rows, skipped = [], []
    for t in survivors.index:
        e = eps_streak(t, cache)
        if e is None:
            skipped.append(t)
        elif e["eps_pass"]:
            rows.append(
                {
                    "ticker": t,
                    "close": round(survivors.loc[t, "close"], 2),
                    "vol_ratio": round(survivors.loc[t, "vol_ratio"], 2),
                    "yoy_%": e["yoy"],
                    "qoq_%": e["qoq"],
                }
            )
    _save_cache(cache)

    print(f"  ด่าน 2 (EPS >25% x3 ไตรมาส YoY): {len(survivors)} → {len(rows)} ตัว")
    if skipped:
        print(f"  ⚠️  ข้าม {len(skipped)} ตัว (ข้อมูล EPS ไม่พอ/ดึงไม่ได้): {', '.join(skipped[:10])}")
    return pd.DataFrame(rows)
