# P6 cache-isolation fix2 — independent VERIFY (Veda)

**mission_id:** m-20260624-cacheiso-fix2-verify · **verifier:** Veda · **date:** 2026-06-24
**verdict:** ✅ **PASS** — real-cache leak closed at the true binding; both deferrals (b/c) are safe, not silent holes.

---

## Summary
Dex's fix2 (conftest.py only) closes the `signal_feed.json` leak at the *real* write surface
(the import-time keyword default), proven empirically (cache byte-identical before==after) and
structurally (guard test proven RED-able). The two deliberately-untouched items are genuinely
safe: `config.CACHE_DIR` has no call-time *writer*, and `signal_state.json`'s same-class hole has
no unstubbed caller in the suite. One non-blocking residual risk flagged (c).

---

## (a) signal_feed.json leak — ✅ CLOSED (real binding redirected)

**Root (confirmed — deeper than the original ticket by 1 layer):** two stacked import-time bindings.
- `signals/feed.py:16` — `append_feed(..., *, path=FEED_PATH)` → real path captured in
  `append_feed.__kwdefaults__["path"]`. Rebinding `feed.FEED_PATH` the *attribute* misses it.
- `signals/run.py:52` — `run_daily(..., append_feed=feed.append_feed)` → captures the *function
  object* at import. Patching `feed.append_feed` the attribute misses it too.
- **Actual leaker:** `tests/test_signals_run.py:53-55` `_harness` builds `seams` that **omit
  `append_feed`** → `run_daily(**seams)` uses the default → `append_feed(fired)` (no `path=`) →
  `cache.write(FEED_PATH, …)` on the real dir, and it writes **even when `fired==[]`** (feed.py:22-24).

**Fix (conftest.py:41-43):** `monkeypatch.setitem(feed.append_feed.__kwdefaults__, "path", feed_tmp)`
mutates the *same dict on the same function object* `run_daily` captured → the redirect reaches the
write. `read_feed.__kwdefaults__` + `feed.FEED_PATH` attribute also redirected for direct readers.
This is the only patch that reaches the write path — verified correct.

**Evidence:**
- `output/_cache` before==after, **all 12 files IDENTICAL** (sha256 + mtime_ns). `signal_feed.json`
  = `de564b13b26a80d05f7b162b45cacd4f6493a2bf060fdfabfcb38868da4a2f50`, mtime `1782290565169139700`
  — unchanged across a full suite run (independent rerun by Veda; matches Dex's reported sha exactly).
- Guard `tests/test_cache.py::test_ca6_*` exercises the **default** path (`append_feed([...], now=1)`
  no `path=`) and asserts the write lands under tmp. **Proven RED-able** (see DoD #4 below).

## (b) config.CACHE_DIR deliberately NOT patched — ✅ SAFE (no call-time writer)

Scanned every `cache.write` surface (write surface = the only way to dirty the real dir):

| writer | path source | reads `config.CACHE_DIR` at call-time? |
|---|---|---|
| `signals/feed.py:23` | `append_feed` kwdefault `FEED_PATH` (import-bound) | no — redirected via (a) |
| `signals/state.py:31` | `_path(cache_dir)` → `config.SIGNAL_STATE` (import-bound) | no — see (c) |
| `news/scout.py:39` | `news_path(cache_dir)` → `NEWS_CACHE` (import-bound) | no |
| `analysis/sentiment.py:115` | `_sentiment_path(cache_dir)` → `SENTIMENT_CACHE` | no |
| `deepdive/chain.py:180` | `_deepdive_path(cache_dir)` → `DEEPDIVE_CACHE` | no |
| `server.py:98` | `_cache_path(coin)` → `server.CACHE_DIR` | no — already patched in conftest |

**Lone call-time reader of `config.CACHE_DIR` = `signals/run.py:33-46 _default_load_current`** — it does
`cache.read(...)` + `sentiment.read_cached(...)` only. **Read-only; cannot dirty the real dir.**
→ Patching `config.CACHE_DIR` would redirect **no writer** (all writers read import-bound constants or a
`cache_dir` param, not `config.CACHE_DIR` live) and would break two invariant tests
(`test_sig_st_signal_state_path_under_cache_dir`, `test_store9_news_path_default_vs_dir`). Dex's
decision to leave it unpatched is **correct**, and the `ponytail:` note (conftest.py:26-29) accurately
states the upgrade trigger ("only if a real *writer* off config.CACHE_DIR appears").

## (c) signal_state.json deliberately untouched — ✅ SAFE now (⚠️ latent, no guard)

Same bug-class as feed: `state.write(coin, current, *, cache_dir=None)` → `_path(None)` →
`config.SIGNAL_STATE` (real). It would leak **iff** a caller passes no `cache_dir`.

**All callers scanned — none leak:**
- `run_daily` default `write_state = lambda c,cur: state.write(c, cur)` (run.py:56, cache_dir=None) is the
  only default-path writer. **Every** `run_daily` test caller stubs `write_state`:
  - `tests/test_signals_run.py` `_harness` → `write_state` stub in `seams` (line 41-55).
  - `tests/test_signals_feed.py` `_seams` → `write_state=lambda coin,current: None` (line 107).
  - No production `run_daily` caller exists in the suite (it's the cron path, fully seam-injected).
- Direct `state.write` callers = `tests/test_signals_state.py` only — all pass `cache_dir=tmp_path`.
→ No unstubbed writer ⇒ `signal_state.json` never written to real dir. Confirmed empirically
(`signal_state.json` in the before==after IDENTICAL set).

**⚠️ Residual risk (non-blocking, flagged for backlog):** unlike feed (now guarded by `test_ca6`),
`signal_state` has **no guard test**. If a future test calls `run_daily` without stubbing `write_state`,
or calls `state.write` without `cache_dir`, it leaks the real `signal_state.json` *silently* — exactly the
regression pattern fix1 missed for feed. Not in this fix's scope; recommend a sibling guard later.

---

## Definition-of-done checklist
1. ✅ **`python -m pytest tests/ -q` (independent rerun)** → **370 passed, 0 failed, 0 skipped** (73.3s).
   Mission estimate was 370 (corrected from 368); matches exactly — Dex's guard `test_ca6` is the +1.
2. ✅ **cache before==after (sha256+mtime, independent)** → all 12 files IDENTICAL, incl. `signal_feed.json`.
3. ✅ **write-surface scan** → every `cache.write` binding accounted for (table above); the only call-time
   `config.CACHE_DIR` reader is read-only; no leaking writer remains.
4. ✅ **guard proven RED-able** — demonstrated safely (scratch tmp, real dir untouched): with the kwdefault
   pointed where the guard checks → assert `(tmp/signal_feed.json).exists()` = **True (green)**; with the
   binding leaked elsewhere → **False (red)** ⇒ `test_ca6` fails. Guard genuinely catches a broken redirect.
5. ✅ **verdict: PASS.**

## Boundaries honored
QA/read-only — no source edited, no commit/push, live signals/cron untouched. Two throwaway verify
scripts created under the project and **deleted**; real `signal_feed.json` confirmed unchanged
(sha `de564b13…` identical after my run). Only this report file was written.

— Veda
