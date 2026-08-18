"""P3 wire-up — deep-dive cache rendered on the dashboard, LLM-free (DD-DB-*).

Two guarantees, mirroring the SENT-DB + SV-1 precedents:
  - SV-1 extension (AST scan): the render path (dashboard.py / server.py) never
    imports requests/urllib/llm, and report() never calls the chain stages
    (chain/data/concept/thesis) — the LLM lives only in the job (deepdive.refresh).
  - DD-DB (runtime): the card expands (native <details>), renders 3 Thai sections +
    trace + disclaimer from the cache, and /report touches no network.
"""
import ast
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import config
import server
from config import DISCLAIMER
from output.dashboard import render_dashboard

ROOT = Path(config.__file__).parent
RENDER_MODULES = [ROOT / "output" / "dashboard.py", ROOT / "server.py"]
# direct imports a render module must never carry (the chain/job may; render may not)
FORBIDDEN_IMPORTS = ("requests", "urllib", "http.client", "analysis.llm")


def _imports(pyfile):
    tree = ast.parse(pyfile.read_text(encoding="utf-8"))
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module)
    return mods


def _func(pyfile, name):
    for n in ast.walk(ast.parse(pyfile.read_text(encoding="utf-8"))):
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    raise AssertionError(f"{name} not found in {pyfile}")


def _called_names(node):
    names = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Name):
                names.add(f.id)
            elif isinstance(f, ast.Attribute):
                names.add(f.attr)
    return names


# --- DD-DB cards from cache (LLM-free fixtures) ---------------------------
def _ok_card(now):
    return {"coin": "BTC", "state": "ok", "stance": "bull",
            "reasoning_th": "แนวโน้มขึ้นจากแรงซื้อและข่าวบวก", "confidence": "สูง",
            "data_section": {"summary": "ข่าวบวก 2 ชิ้น sentiment bullish"},
            "concept_section": {"drivers": ["ETF inflow"], "narrative": "ข่าวหนุนราคา"},
            "sources": ["https://r/1", "https://hn/2"],
            "ta_refs": {"situation": "trending-up", "techniques": ["RSI", "MACD"]},
            "disclaimer": DISCLAIMER, "ts": now}


def _unavailable_card(now):
    return {"coin": "BTC", "state": "unavailable", "stance": None,
            "reasoning_th": "วิเคราะห์เชิงลึกไม่พร้อมในขณะนี้", "confidence": None,
            "data_section": None, "concept_section": None, "sources": [],
            "ta_refs": {}, "disclaimer": DISCLAIMER, "ts": now}


# === SV-1 extension: render path proven LLM-free by AST scan ==============
def test_dddb_sv1_render_modules_never_import_llm():
    for f in RENDER_MODULES:
        mods = _imports(f)
        bad = [m for m in mods for p in FORBIDDEN_IMPORTS if m == p or m.startswith(p + ".")]
        assert not bad, f"{f.name} imports {bad} on the render path"


def test_dddb_sv1_dashboard_never_imports_deepdive():
    # dashboard is pure presentation: it receives cards as data, never reaches the chain
    mods = _imports(ROOT / "output" / "dashboard.py")
    assert not any(m == "deepdive" or m.startswith("deepdive.") for m in mods)


def test_dddb_sv1_report_never_calls_chain_stages():
    called = _called_names(_func(ROOT / "server.py", "report"))
    assert not (called & {"chain", "data", "concept", "thesis", "refresh"})


# === DD-DB runtime: card expands + renders 3 sections from cache =========
def test_dddb1_card_has_toggle_and_three_sections():
    now = time.time()
    html = render_dashboard({"BTC": None}, now=now, deepdive={"BTC": _ok_card(now)})
    assert "<details" in html and "<summary>" in html          # native toggle, no JS
    assert "Data" in html and "Concept" in html and "Thesis" in html


def test_dddb2_trace_disclaimer_and_confidence_render():
    now = time.time()
    html = render_dashboard({"BTC": None}, now=now, deepdive={"BTC": _ok_card(now)})
    assert 'href="https://r/1"' in html and 'href="https://hn/2"' in html  # news trace
    assert "trending-up" in html and "RSI" in html             # TA situation/techniques trace
    assert "ความเชื่อมั่น" in html and "สูง" in html            # confidence band
    assert "ไม่ใช่คำแนะนำการลงทุน" in html                      # disclaimer


def test_dddb3_unavailable_state_renders_gracefully():
    now = time.time()
    html = render_dashboard({"BTC": None}, now=now, deepdive={"BTC": _unavailable_card(now)})
    assert "วิเคราะห์เชิงลึกไม่พร้อม" in html                    # honest, no crash


def test_dddb4_optional_deepdive_unchanged_grid():
    now = time.time()
    base = render_dashboard({"BTC": None}, now=now)
    same = render_dashboard({"BTC": None}, now=now, deepdive=None)
    assert base == same                                         # omitting it = byte-identical


# === DD-DB: /report renders the cached deep-dive with zero network ========
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(server, "_cache_path", lambda c: tmp_path / f"{c}.json")
    server.JOBS.clear()
    return TestClient(server.app)


def test_dddb5_report_renders_cached_deepdive_no_network(client, monkeypatch, tmp_path):
    from deepdive import chain as dd
    good = '{"summary":"s","drivers":["d"],"narrative":"n","stance":"bull","reasoning":"r","confidence":"สูง"}'
    dd.refresh({"BTC": {"news": {"count": 1, "sources": ["https://x/1"]},
                        "ta_full": {"situation": "trending-up"}, "indicators": {"rsi": 65.0}}},
               llm=lambda p, m=None: good, now=time.time(), cache_dir=tmp_path)
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("network on render!")))
    html = client.get("/report").text
    assert "<details" in html and "บทสรุป (Thesis)" in html     # cached card rendered, no LLM


def test_dddb6_deepdive_job_runs_chain_off_render_path(client, monkeypatch):
    ran = {}
    monkeypatch.setattr(server, "DEEPDIVE", lambda: ran.setdefault("ran", True))
    assert client.post("/deepdive").status_code == 200
    assert ran.get("ran")                                       # background job fired the chain
