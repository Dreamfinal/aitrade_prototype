# P2_GATE.md — News/Sentiment Scout: สัญญากลาง (frozen by Rey, 2026-06-22)

> Gate ของ Design.md §6 Phase 2: **"news-scout = เจ้าของชั้น ingest แหล่งเดียว → เขียน cache กลาง → ตัวอื่นอ่าน ไม่ scrape ซ้ำ"**
> ไฟล์นี้ = สัญญาที่ Dex implement และ Veda เขียน test ยึดร่วมกัน. **canonical design ยังเป็น Design.md** — ไฟล์นี้แค่ freeze รายละเอียด P2 ให้ลงมือได้.

---

## 1. เจ้าของชั้น ingest (ownership boundary) — ข้อบังคับเหล็ก

- **`news/scout.py` = ตัวเดียวในระบบที่ยิง network หาข่าวได้** และ **ตัวเดียวที่ import `news/sources/*`**.
- ชั้น analysis/sentiment **ห้าม** import `news/sources/*` และ **ห้ามยิง network เอง** — อ่าน cache กลางผ่าน `news/store.read_news()` เท่านั้น.
- กฎนี้ทดสอบได้ (invariant): ไฟล์ใน `analysis/` ห้ามมี import `news.sources` / `requests` ในเส้น sentiment.

```
news/
  scout.py        # orchestrator: รวมทุก source → engagement → เขียน cache กลาง (เจ้าของ ingest)
  sources/
    reddit.py     # Reddit .json   (tier1)
    hn.py         # HN Algolia API (tier1)
    # searx.py / rss.py  → tier1 เพิ่ม (Step 3)
    # browser.py        → agent-browser fallback tier2 (Step 3)
  engagement.py   # 30-day window + cap 3/author + normalize score
  store.py        # read contract (อ่านอย่างเดียว) ให้ฝั่ง analysis
analysis/
  sentiment.py    # อ่าน store.read_news() → Ollama สรุป → sentiment card (Step 2)
```

## 2. Cache กลาง — ที่อยู่ + schema

- **กลไก: reuse `output/cache.py` เดิม** (atomic `os.replace`, soft-fail read) — ไม่สร้าง cache ใหม่ (ponytail).
- **ที่อยู่: ไฟล์เดียว** `config.CACHE_DIR / "news.json"` (เพิ่ม helper `config.NEWS_CACHE = CACHE_DIR / "news.json"`).
- payload (อยู่ใน wrapper `{ts, payload}` ของ cache.py):

```python
payload = {
  "items": [
    {
      "id": "<source>:<native_id>",   # dedupe key เสถียร (เช่น "reddit:abc123")
      "source": "reddit"|"hn"|"searx"|"browser",
      "title": str,
      "url": str,                      # ★ Design บังคับ: เก็บ url ทุกข่าว
      "author": str|None,
      "created_utc": float,            # epoch sec — ใช้ตัด 30-day window
      "engagement": int,               # raw (upvotes/points)
      "engagement_score": float,       # หลัง cap-3/author + 30d normalize
      "coins": [str],                  # watchlist coins ที่ข่าวนี้พูดถึง (tag ตอน ingest)
      "snippet": str                   # ข้อความสั้นให้ LLM อ่าน — ไม่ scrape full article
    }
  ],
  "by_coin": {"BTC": ["<id>", ...]},   # index → sentiment อ่านต่อเหรียญได้ตรง
  "window_days": 30,
  "fetched_sources": ["reddit","hn"],  # source ไหน "รันสำเร็จ" จริงรอบนี้ (degrade-aware §7.7)
}
```

## 3. สัญญา read (ให้ฝั่ง analysis เรียก — ไม่ import sources)

`news/store.py`:
```python
def news_path(cache_dir=None) -> Path        # default = config.NEWS_CACHE
def read_news(coin=None, cache_dir=None, now=None, ttl_min=None) -> list[item]
    # coin=None → ทุก item ; coin="BTC" → กรองผ่าน by_coin index
    # cache หาย/พัง/stale → คืน [] (soft-fail แบบ cache.read; ไม่ throw, ไม่ trigger fetch)
def meta(cache_dir=None) -> dict             # {ts, age_min, fetched_sources, window_days} หรือ {} ถ้าไม่มี
```
ฝั่ง sentiment (Step 2): `items = read_news("BTC")` → ถ้า `[]` = การ์ดขึ้น "ยังไม่มีข่าว" (honest), ไม่ใช่ error.

## 4. กฎทีมที่บังคับใน P2 (ตรวจเป็น invariant)

1. **ฟรีก่อน** — Reddit .json / HN API / SearXNG เท่านั้น; **X(Twitter)/SerpAPI/Tavily/premium = ห้าม** (เช็คเหมือน `config.is_paid_endpoint`).
2. **single-owner ingest** — §1 (analysis ไม่ scrape).
3. **เก็บ url ทุก item** — §2 schema บังคับ field `url`.
4. **honest** — sentiment card แนบ `sources:[url...]` + `disclaimer` (เหมือน analyze.py); LLM พากย์ความรู้สึก ไม่แต่งตัวเลข engagement.
5. **degrade ไม่ล้มทั้ง run** (§7.7) — source ใดล่ม → log แล้วข้าม, เขียน cache เท่าที่ได้ + `fetched_sources` บอกความจริง.
6. **throttle** — Reddit .json ~10 req/min → reuse `TokenBucket` (data_provider/base.py).
7. **TDD + inject session** — source fetchers รับ `session=` (เหมือน bitkub `fetch_ohlcv(session=...)`) → test ใช้ fixture JSON ไม่ยิง net จริง.

## 5. ขั้นการลงมือ (เล็กรันได้ก่อน — data spine ก่อน feature)

- **Step 1 (Dex, mission p2-step1):** `news/sources/{reddit,hn}.py` (tier1) + `engagement.py` + `news/scout.py` เขียน cache กลาง + `news/store.py` read contract. **ไม่แตะ LLM/dashboard.** = data spine.
- **Step 2 (รอ Step1 เขียว):** `analysis/sentiment.py` อ่าน cache → Ollama (typhoon-4b บน PC) สรุป → การ์ด sentiment บน dashboard.
- **Step 3 (ทีหลัง):** SearXNG/RSS tier1 เพิ่ม + agent-browser tier2 fallback + engagement refine.
- **deferred owner-gate:** finBERT/transformers = **dep ใหม่ → escalate owner ก่อน** (ยังไม่ทำ; Ollama-only พิสูจน์ก่อนว่าพอไหม — YAGNI).

> Rey freeze สัญญานี้ 2026-06-22. แก้สัญญา = แจ้ง Rey (อย่าแก้เงียบ ๆ เดี๋ยว Dex/Veda หลุดจากกัน).

---

## 6. Step 2 — decisions ที่ Rey เคาะ (2026-06-22, ปิดคำถามค้างของ Dex/Veda)

ตอบคำถามค้างจากรายงาน Step 2 (Dex) + 8 ความเสี่ยงของ Veda — ล็อกไว้ที่นี่เป็น record:

- **label set + fallback (Veda #1, Dex):** เซ็ตตายตัว `{bullish, bearish, neutral}` · parse พัง/นอกเซ็ต/ว่าง → `neutral` · `no_news` → state `"no_news"` (ไม่ใช่ label) — **อนุมัติตามที่ Dex ทำ.** ไม่ต้องมี state `"unknown"` แยก (YAGNI).
- **stale (Veda #7):** Step 2 คง **เงียบ** (`stale → [] → no_news`) ตามสัญญา §3 ปัจจุบัน — **อนุมัติ.** age-banner (ผ่าน `store.meta()`) = defer ไป Step 3.
- **sources cap (Veda #3):** cap **N=5** dedupe url เรียง `engagement_score` มาก→น้อย (Dex เลือกเองได้ถ้าจำเป็น แต่ default = 5).
- guards #2/#4/#5/#6/#8 = Dex ทำตามแล้ว (short-circuit ก่อน LLM, ตัวเลขจาก data, reuse `_scrub`, `read_news(coin)`, UI ไม่ผูก DOM ตาย) — ไม่มี decision เพิ่ม.

## 7. Step 3 sentiment-cache wire — สัญญา (frozen by Rey, 2026-06-22)

> ปัญหาที่ Dex ชี้ถูก: `summarize()` เรียก LLM → ใส่ใน `/report` ไม่ได้ (ติด invariant **SV-1 "read cache only, never fetch/LLM"**). โชว์ sentiment สดบนเว็บต้องมีชั้น cache แบบเดียวกับ scout→cache→report.

- **pattern = มิเรอร์ scout:** compute LLM ตอน **job** (ไม่ใช่ตอน render) → เขียน cache → `/report`+dashboard อ่าน LLM-free.
- **กลไก:** reuse `output/cache.py` เดิม (atomic, soft-fail) — ไม่สร้าง cache ใหม่.
- **ที่อยู่:** `config.CACHE_DIR / "sentiment.json"` (เพิ่ม helper `config.SENTIMENT_CACHE`).
- **schema (ใน wrapper `{ts, payload}` ของ cache.py):**
  ```python
  payload = {
    "by_coin": {"BTC": <card>, ...},   # card = ผลลัพธ์ summarize() ทั้งก้อน (มี count/sources/disclaimer/label/reason ครบอยู่แล้ว)
    "model": str,                       # model ที่ใช้พากย์รอบนี้
  }
  ```
- **compute step:** ฟังก์ชัน refresh (เสนอ `analysis/sentiment.py: refresh(coins, *, read=store.read_news, llm=None, ...) -> payload`) วน coin → `summarize()` → รวม → เขียน cache. **LLM call อยู่ที่นี่ที่เดียว.** รันต่อจาก scout ingest ในจ็อบเดียวกัน (news cache สดก่อน → sentiment พากย์ทับ).
- **read step:** reader read-only soft-fail (คืน card หรือ `no_news`/`{}` เมื่อ cache หาย/พัง) ให้ `/report`+dashboard เรียก — **ห้ามเรียก LLM/fetch.**
- **invariant ใหม่ (Veda เขียน test):** เส้น `/report`+render **ไม่ import/เรียก LLM** (สแกน AST เหมือน P2INV-1/SENT-INV) → SV-1 ยังจริง. honest มาฟรี (card ใน cache มี count/sources/disclaimer อยู่แล้ว).
- **ขอบเขต Step 3 อื่น (เดิม):** SearXNG/RSS tier1 + agent-browser tier2 fallback + engagement refine — ตามสัญญา NS-* เดิม (รับ session/คืน None เมื่อล่ม). **finBERT/transformers = dep ใหม่ = ยัง deferred owner-gate** (ห้ามแตะใน Step 3).
