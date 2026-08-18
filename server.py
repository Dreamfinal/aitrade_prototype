"""server.py — FastAPI: /report (read-only), /analyze/{coin}, /analyze-all.

No trading/account route exists (INV-4 / SV-6) — this server can read prices and
render, never place an order. The heavy analyse runs as a background job; tests
inject a stub via server.ANALYZE so they need no network/pandas.
"""
import inspect
import json
import pathlib
import time

import math
import os

from fastapi import BackgroundTasks, Body, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response

from config import CACHE_DIR, DEFAULT_ENGINE, DEFAULT_MODEL, WATCHLIST
from output import cache, chart, cockpit, dashboard
from analysis import sentiment   # read_cached only on render path; LLM stays in refresh (SV-1)
from deepdive.chain import read_cached_deepdive  # cache-only reader; the chain's LLM stays in refresh (SV-1)
from signals import feed   # cache-only in-page notification feed (SV-1)

app = FastAPI(title="AITrade")

# coin -> "running" | "done" | "error"
JOBS: dict[str, str] = {}


def _cache_path(coin):
    return CACHE_DIR / f"{coin}.json"


def default_analyze(coin, engine=DEFAULT_ENGINE, model=DEFAULT_MODEL, market="crypto"):
    """Production analyse — needs pandas/Ollama (Phase 1 deps). Tests override ANALYZE.

    engine selects the indicator engine (A/B): "pandas" vs "pandas-ta-classic".
    model selects the LLM (A/B); analyze_coin already accepts model=.
    market routes the data source via the registry (default crypto = unchanged behaviour).
    """
    from analysis.analyze import analyze_coin
    from data_provider.registry import get_provider
    from analysis.engines import ENGINE_FNS, resolve_key
    key = resolve_key(engine)   # canonical: unknown -> default, so the echo matches the fn used
    provider = get_provider(market)
    return analyze_coin(coin, fetcher=provider.fetch_ohlcv,
                        indicators_fn=ENGINE_FNS[key], engine=key, model=model,
                        env_fn=_env_fn(provider, coin, market))


def _env_fn(provider, coin, market):
    """Build Layer B's env_fn for MT5 markets, or None for crypto (Bitkub has no swap/spread
    cost model — env guards are forex/metals-specific). The closure pulls live symbol_info +
    the weekly-cached news calendar only when a `trade` verdict actually needs vetting."""
    if market == "crypto" or not hasattr(provider, "get_symbol_info"):
        return None
    from analysis import env_layer, news_calendar

    def run(df, levels):
        symbol_info = provider.get_symbol_info(coin)
        if symbol_info is None:
            return None
        return env_layer.evaluate(
            df, levels, symbol_info=symbol_info,
            news_events=news_calendar.high_impact_events(),
            is_gold="XAU" in coin.upper(),
        )
    return run


# swappable seam for tests (monkeypatch server.ANALYZE)
ANALYZE = default_analyze


def default_ingest():
    """News+sentiment refresh job (P2_GATE §7): scout ingests fresh news -> sentiment
    narrates over it. Net/LLM live here (job side), never on /report. Lazy imports keep
    the render path's module graph LLM-free."""
    from news import scout
    from analysis import sentiment
    scout.scout()                              # news cache fresh first (degrade-aware §7.7)
    return sentiment.refresh(WATCHLIST)        # then narrate over the fresh news


# swappable seam for tests (monkeypatch server.INGEST)
INGEST = default_ingest


def default_deepdive():
    """Deep-dive job (P3_GATE §3): assemble OUR facts from the sentiment + analyse caches,
    run the CoT chain per coin, write the deep-dive cache. The ONLY LLM caller on the
    deep-dive side — /report reads the cache LLM-free (SV-1). Lazy import keeps the
    chain (urllib/llm) off the module-level render graph. Run after /ingest + /analyze."""
    from deepdive import chain as deepdive   # lazy: LLM lives here, never on the render path
    sent = sentiment.read_cached(cache_dir=CACHE_DIR)   # {coin: card}, cache-only
    inputs = {}
    for coin in WATCHLIST:
        entry = cache.read(_cache_path(coin))
        result = entry["payload"] if entry else {}
        inputs[coin] = {
            "news": sent.get(coin),
            "ta_full": result.get("ta_full"),
            # P3 §4(ก): the scalar indicators live under result["indicators"] (analyze_coin
            # exposes them); the analyze payload itself has no top-level rsi/atr/... so passing
            # `result` left key_numbers empty. {} on the no-data path -> honest empty.
            "indicators": result.get("indicators", {}),
        }
    return deepdive.refresh(inputs, cache_dir=CACHE_DIR)


# swappable seam for tests (monkeypatch server.DEEPDIVE)
DEEPDIVE = default_deepdive


def _clean_ohlcv_df(df):
    """Dedup duplicate timestamps (keep last = freshest bar) + sort ascending. Bitkub returns
    the current day twice (closed bar + a tiny-volume forming bar) -> duplicate index; a dup or
    out-of-order time makes lightweight-charts reject the WHOLE series, so every candle vanishes
    (the XRP 'no candles' bug, P7.3 item4). Cleaning the *df* (not the outgoing candle list) keeps
    df_to_candles(df) and candlestick_markers(df) row-for-row 1:1, so the marker idx->time map
    can't drift (P7.2 invariant: marker.time ∈ candle.time). None/empty -> passthrough."""
    if df is None or len(df) == 0:
        return df
    return df[~df.index.duplicated(keep="last")].sort_index()


def df_to_candles(df):
    """OHLCV DataFrame (index=datetime, cols open/high/low/close/volume, old->new) ->
    lightweight-charts rows [{"time": <unix_sec>, open,high,low,close,volume}]. None -> []."""
    if df is None or len(df) == 0:
        return []
    out = []
    for ts, row in df.iterrows():
        out.append({"time": int(ts.timestamp()),
                    "open": float(row["open"]), "high": float(row["high"]),
                    "low": float(row["low"]), "close": float(row["close"]),
                    "volume": float(row["volume"])})
    return out


def default_fetch_ohlcv(coin, limit=200, resolution="1D", market="crypto"):
    """Production candle feed (P7 §10): fetch live OHLCV via the registry's provider, return the
    last `limit` candles as lightweight-charts rows. pandas/net live here — tests override
    FETCH_OHLCV. Provider unavailable -> [] (honest empty, the endpoint never 500s)."""
    from data_provider.registry import get_provider
    df = _clean_ohlcv_df(get_provider(market).fetch_ohlcv(coin, resolution=resolution))
    candles = df_to_candles(df)
    return candles[-limit:] if limit else candles


# swappable seam for tests (monkeypatch server.FETCH_OHLCV)
FETCH_OHLCV = default_fetch_ohlcv


def default_fetch_markers(coin, limit=200, resolution="1D", market="crypto"):
    """Production marker feed (P7.2): fetch the SAME OHLCV as the chart, run the pure
    candlestick_markers detector, then map each positional idx -> that candle's unix time and
    keep only markers inside the truncated last-`limit` window. That guarantees every
    marker.time ∈ the candle times setData uses — lightweight-charts silently drops off-series
    markers (mission ⚠️). pandas/net live here — tests override FETCH_MARKERS. No data -> []."""
    from data_provider.registry import get_provider
    from analysis.patterns import candlestick_markers
    df = _clean_ohlcv_df(get_provider(market).fetch_ohlcv(coin, resolution=resolution))   # same cleaned df both consumers see
    candles = df_to_candles(df)
    if not candles:
        return []
    keep = set(c["time"] for c in (candles[-limit:] if limit else candles))
    out = []
    for m in candlestick_markers(df):
        t = candles[m["idx"]]["time"]            # same df -> same order as df_to_candles
        if t in keep:                            # marker must land in the shown window
            out.append({"time": t, "dir": m["dir"], "label": m["label"]})
    return out


# swappable seam for tests (monkeypatch server.FETCH_MARKERS)
FETCH_MARKERS = default_fetch_markers

# Bitkub REST resolutions (DP-2); junk tf -> fail-closed 400 (validate at the trust boundary)
_TF_ALLOWED = {"1", "5", "15", "60", "240", "1D"}


def _seam_kwargs(fn, limit, tf):
    """Pass resolution only to a seam that accepts it — keeps pre-P7.2 test stubs
    (coin, limit=) working while production fns take resolution=. Mirrors _run_job's
    inspect-and-pass-what-it-takes idiom."""
    kwargs = {"limit": limit}
    if "resolution" in inspect.signature(fn).parameters:
        kwargs["resolution"] = tf
    return kwargs


def _run_job(coin, engine=DEFAULT_ENGINE, model=DEFAULT_MODEL):
    try:
        # test stubs override ANALYZE with a 1-arg fn; only pass params it accepts
        fn = ANALYZE
        params = inspect.signature(fn).parameters
        kwargs = {}
        if "engine" in params:
            kwargs["engine"] = engine
        if "model" in params:
            kwargs["model"] = model
        result = fn(coin, **kwargs)
        cache.write(_cache_path(coin), result)
        JOBS[coin] = "done"
    except Exception:
        JOBS[coin] = "error"


@app.get("/report", response_class=HTMLResponse)
def report():
    """SV-1: read cache only, never fetch/LLM (sentiment too — read_cached is cache-only)."""
    now = time.time()
    reports = {}
    for coin in WATCHLIST:
        entry = cache.read(_cache_path(coin))
        reports[coin] = entry["payload"] if entry else None
    sentiment_cards = sentiment.read_cached(cache_dir=CACHE_DIR, now=now)   # {} if no cache
    deepdive_cards = read_cached_deepdive(cache_dir=CACHE_DIR, now=now)     # {} if no cache, LLM-free
    notifications = feed.read_feed()                                       # [] if no feed -> empty section
    return dashboard.render_dashboard(reports, now=now, sentiment=sentiment_cards,
                                      deepdive=deepdive_cards, notifications=notifications)


@app.post("/analyze/{coin}")
def analyze(coin: str, background_tasks: BackgroundTasks,
            engine: str = DEFAULT_ENGINE, model: str = DEFAULT_MODEL):
    """SV-2/SV-3: start a job for a watchlist coin; unknown coin -> 404."""
    if coin not in WATCHLIST:
        raise HTTPException(status_code=404, detail=f"{coin} not in watchlist")
    JOBS[coin] = "running"
    background_tasks.add_task(_run_job, coin, engine, model)
    return {"coin": coin, "state": "running"}


@app.post("/analyze-all")
def analyze_all(background_tasks: BackgroundTasks,
                engine: str = DEFAULT_ENGINE, model: str = DEFAULT_MODEL):
    """SV-4: trigger every coin; one bad coin can't sink the batch (per-job error)."""
    for coin in WATCHLIST:
        JOBS[coin] = "running"
        background_tasks.add_task(_run_job, coin, engine, model)
    return {"states": {c: JOBS[c] for c in WATCHLIST}}


@app.post("/ingest")
def ingest(background_tasks: BackgroundTasks):
    """P2 §7: refresh news+sentiment caches in the background. LLM/fetch run here,
    off the render path — /report stays cache-only (SV-1)."""
    background_tasks.add_task(INGEST)
    return {"state": "running"}


@app.post("/deepdive")
def deepdive_job(background_tasks: BackgroundTasks):
    """P3 §3: refresh the deep-dive cache in the background (run after /ingest + /analyze).
    The CoT/LLM runs here, off the render path — /report stays cache-only (SV-1)."""
    background_tasks.add_task(DEEPDIVE)
    return {"state": "running"}


@app.get("/ohlcv/{coin}")
def ohlcv(coin: str, limit: int = 200, tf: str = "1D"):
    """P7 §10 / P7.2: lazy candle feed for the chart. Unknown coin -> 404 (mirrors /analyze);
    `tf` (timeframe) optional, default 1D, validated against the Bitkub allowlist (junk -> 400,
    fail-closed). Fetched live (not cached) via the FETCH_OHLCV seam. Provider down / no data
    -> [] (honest empty), never 500 — the dashboard stays up."""
    if coin not in WATCHLIST:
        raise HTTPException(status_code=404, detail=f"{coin} not in watchlist")
    if tf not in _TF_ALLOWED:
        raise HTTPException(status_code=400, detail=f"bad timeframe {tf!r}")
    try:
        return FETCH_OHLCV(coin, **_seam_kwargs(FETCH_OHLCV, limit, tf))
    except Exception:
        return []


@app.get("/markers/{coin}")
def markers(coin: str, limit: int = 200, tf: str = "1D"):
    """P7.2: per-bar candlestick-pattern markers for the chart, tf-specific (markers bind to
    bars, unlike S/R price lines). Same guards as /ohlcv: 404 unknown coin, 400 bad tf. Via
    the FETCH_MARKERS seam; provider down / no data -> [] (never 500). Every marker.time is a
    candle time the chart already plotted (the seam aligns to the truncated window)."""
    if coin not in WATCHLIST:
        raise HTTPException(status_code=404, detail=f"{coin} not in watchlist")
    if tf not in _TF_ALLOWED:
        raise HTTPException(status_code=400, detail=f"bad timeframe {tf!r}")
    try:
        return FETCH_MARKERS(coin, **_seam_kwargs(FETCH_MARKERS, limit, tf))
    except Exception:
        return []


# ── DB-PORT: wallet / P&L panel (live, off the cache-only /report path) ──────────
# Holdings + cash live in a local JSON the owner edits (no Bitkub key needed yet — W4 gated).
# Each coin is valued at the SAME live price the chart uses (FETCH_OHLCV last close) so the panel
# and chart can never disagree. baseline (ทุนตั้งต้น) is set to the first computed total and
# persisted, so % growth is measured from the day the owner first opened the panel.
_HOLDINGS_PATH = pathlib.Path(__file__).parent / "output" / "portfolio_holdings.json"
_BASELINE_PATH = pathlib.Path(__file__).parent / "output" / "portfolio_baseline.json"


def _last_price(coin):
    """Live last close via the chart's own feed (FETCH_OHLCV) — panel & chart share one price."""
    candles = FETCH_OHLCV(coin, **_seam_kwargs(FETCH_OHLCV, 1, "1D"))
    return candles[-1]["close"] if candles else None


def _read_baseline(current_total):
    """ทุนตั้งต้น: อ่านจากไฟล์; ไม่มี -> ตั้ง = total ปัจจุบัน (วันแรกที่เปิดดู) แล้วบันทึก.
    ponytail: set-on-first-view. ลบ portfolio_baseline.json (หรือแก้ baseline_thb) เพื่อรีเซ็ต."""
    if _BASELINE_PATH.exists():
        try:
            return json.loads(_BASELINE_PATH.read_text(encoding="utf-8")).get("baseline_thb")
        except Exception:
            pass
    _BASELINE_PATH.write_text(json.dumps({"baseline_thb": current_total}), encoding="utf-8")
    return current_total


def compute_portfolio():
    """Read holdings+cash from the local file, value each watchlist coin at the live price the
    chart uses, return the pf dict _portfolio_block renders. No file -> None (panel hidden).
    Off-watchlist coin or price unavailable -> value None (honest blank, never a fake 0)."""
    if not _HOLDINGS_PATH.exists():
        return None
    data = json.loads(_HOLDINGS_PATH.read_text(encoding="utf-8"))
    cash = data.get("cash_thb") or 0
    holdings, coin_value = [], 0.0
    for h in data.get("holdings", []):
        coin, amt = h.get("coin"), (h.get("amount") or 0)
        price = _last_price(coin) if coin in WATCHLIST else None
        val = price * amt if price is not None else None
        if val:
            coin_value += val
        holdings.append({"coin": coin, "amount": amt, "value_thb": val})
    total = cash + coin_value
    return {"total_thb": total, "baseline_thb": _read_baseline(total),
            "cash_thb": cash, "holdings": holdings, "ts": time.time()}


@app.get("/portfolio", response_class=HTMLResponse)
def portfolio_panel():
    """Live wallet/P&L panel fragment, fetched client-side like the chart (keeps /report cache-only,
    SV-1). Reuses dashboard._portfolio_block — one renderer for SSR/preview/live. Any error / no
    holdings -> '' (the slot just stays empty, the dashboard never breaks)."""
    try:
        return dashboard._portfolio_block(compute_portfolio())
    except Exception:
        return ""


@app.get("/account")
def account():
    """T3: MT5 account snapshot (balance/equity/margin/...) for the portfolio panel (MT5-only,
    forex/metals). Terminal offline / unreachable -> {} (honest empty), never 500 — a closed
    terminal leaves the panel blank, it doesn't break the dashboard (spec risk #1)."""
    from data_provider.registry import get_provider
    try:
        return get_provider("metals").get_account() or {}
    except Exception:
        return {}


@app.get("/positions")
def positions():
    """T3: MT5 open positions for the portfolio panel (MT5-only). Terminal offline / no open
    trades -> [] (honest empty), never 500 (same contract as /account, /ohlcv)."""
    from data_provider.registry import get_provider
    try:
        return get_provider("metals").get_positions() or []
    except Exception:
        return []


@app.get("/overlay/{coin}")
def overlay(coin: str):
    """P7.1: lazy analysis overlay for the chart. Reads the cached analyze payload
    (LLM-free, SV-1) and runs the tested chart_overlay assembler — top-3/drop-null
    logic stays in Python, the frontend just draws. Unknown coin -> 404 (mirrors
    /ohlcv); no cache -> honest-empty overlay (all-null levels), never 500."""
    if coin not in WATCHLIST:
        raise HTTPException(status_code=404, detail=f"{coin} not in watchlist")
    entry = cache.read(_cache_path(coin))
    payload = entry["payload"] if entry else {}
    return chart.chart_overlay(payload)


@app.get("/techniques/{coin}")
def techniques(coin: str):
    """P7.3: full ranked techniques + 'avoid' (x ห้ามใช้) for the technique selector.
    Reads the cached analyze payload (LLM-free, SV-1) — unlike /overlay's top-3 chart
    corner, this returns the FULL ranked list so the selector has every option. Unknown
    coin -> 404 (mirrors /overlay); no cache -> honest-empty, never 500."""
    if coin not in WATCHLIST:
        raise HTTPException(status_code=404, detail=f"{coin} not in watchlist")
    entry = cache.read(_cache_path(coin))
    ta = ((entry["payload"] if entry else {}) or {}).get("ta_full") or {}
    return {"situation": ta.get("situation"),
            "ranked": ta.get("techniques") or [],
            "avoid": ta.get("avoid") or []}


# ── Wave 6: smart-money decision cockpit (XAUUSD) ────────────────────────────────
# GET /smartmoney = evidence JSON Rex reads · POST /smartmoney/verdict = Rex writes his call
# (atomic, validated) · GET /cockpit = the owner-facing page. The evidence gather is a seam
# (tests stub it so no test touches MT5/CFTC), mirroring the ANALYZE/FETCH_OHLCV pattern.
_VERDICT_ACTIONS = {"long", "short", "flat"}


def default_gather_evidence():
    """Production evidence snapshot — needs MT5 + CFTC. Tests override GATHER_EVIDENCE."""
    from smartmoney.evidence import gather_evidence
    return gather_evidence()


# swappable seam for tests (monkeypatch server.GATHER_EVIDENCE)
GATHER_EVIDENCE = default_gather_evidence


def _verdict_path():
    """Resolved at call time so the conftest CACHE_DIR monkeypatch (tmp) is honoured."""
    return CACHE_DIR / "rex_verdict.json"


def _clean_verdict(payload):
    """Validate Rex's call at the trust boundary (kept order-ready for Wave 7). Bad -> ValueError."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    action = payload.get("action")
    if action not in _VERDICT_ACTIONS:
        raise ValueError(f"action must be one of {sorted(_VERDICT_ACTIONS)}")
    out = {"action": action}
    for k in ("size", "entry", "sl", "target", "rr"):
        v = payload.get(k, 0.0)
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"{k} must be a number")
        if not math.isfinite(v):
            raise ValueError(f"{k} must be finite")
        out[k] = v
    conf = payload.get("confidence", 0)
    try:
        conf = int(conf)
    except (TypeError, ValueError):
        raise ValueError("confidence must be an int 0-100")
    if not 0 <= conf <= 100:
        raise ValueError("confidence must be 0-100")
    out["confidence"] = conf
    out["reasoning"] = str(payload.get("reasoning", ""))
    ts = payload.get("ts")
    out["ts"] = int(ts) if isinstance(ts, (int, float)) else int(time.time())
    return out


def _read_verdict():
    p = _verdict_path()
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


@app.get("/smartmoney")
def smartmoney():
    """Live evidence dict for Rex to reason over (native). MT5/CFTC down -> {error,...} honest."""
    return GATHER_EVIDENCE()


@app.post("/smartmoney/verdict")
def post_verdict(payload: dict = Body(...)):
    """Rex writes his call -> validated + atomic-written to cache. Bad payload -> 400 (no write)."""
    try:
        clean = _clean_verdict(payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    p = _verdict_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(clean, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)                       # atomic: cockpit never reads a half-written file
    return {"ok": True, "verdict": clean}


@app.get("/cockpit", response_class=HTMLResponse)
def cockpit_page():
    """Owner-facing decision screen: honesty bar + Rex's call + evidence + chart + live portfolio."""
    ev = GATHER_EVIDENCE()
    try:
        candles = default_fetch_ohlcv("XAUUSD", limit=200, market="metals")   # reuse registry+df_to_candles
    except Exception:
        candles = []
    return cockpit.render_cockpit(ev, _read_verdict(), candles)


# vendored lightweight-charts (Apache-2.0) — read once, served from our own origin so
# the chart works offline (no CDN). Inlining 160KB into every /report would bloat the
# cache-fast render path; a route lets the page lazy-load it only when a chart opens.
_LIB_PATH = pathlib.Path(__file__).parent / "output" / "vendor" / "lightweight-charts.standalone.production.js"
_LIB_JS = _LIB_PATH.read_text(encoding="utf-8") if _LIB_PATH.exists() else ""


@app.get("/vendor/lightweight-charts.js")
def vendor_lib():
    """Serve the vendored charting lib. Missing file -> 404 (the card shows an honest
    'load failed' note instead of crashing the dashboard)."""
    if not _LIB_JS:
        raise HTTPException(status_code=404, detail="chart library not vendored")
    return Response(content=_LIB_JS, media_type="application/javascript")


@app.get("/jobs/{coin}")
def job_state(coin: str):
    """SV-5: dashboard polls running/done."""
    return {"coin": coin, "state": JOBS.get(coin, "idle")}
