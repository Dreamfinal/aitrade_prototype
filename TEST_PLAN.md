# TEST_PLAN — AITrade Phase 1 (MVP dashboard)

> **ผู้ออกแบบ:** Veda (QA) · mission `m-20260622-rey-veda-testplan`
> **คู่กับ:** Dex (spike P0 §9) — test design นี้ไม่ขึ้นกับว่า fetcher ใช้ CCXT หรือ REST (behavior contract เท่านั้น)
> **canonical design ->** `Design.md` (อ้าง §3 สูตร, §6 DoD, §7 ความเสี่ยง, §8 โครง, §9 verify)
>
> **นี่คือ test DESIGN ไม่ใช่ test code** — นิยาม "อะไรคือถูก" (input -> expected) ให้ Dex แปลงเป็น `test_*.py` แบบ TDD (red->green) เอง
> **Veda ไม่เขียน production code และไม่เขียนไฟล์ `test_*.py`**

---

## 0. หลักการเขียนเทสต์ (ส่งต่อ Dex)

- **Deterministic ก่อนเสมอ** — ตัวเลขสำคัญ (ATR/SL/target/RR) เทสต์ด้วย **fixture ตายตัว** (§1) ไม่พึ่ง network สด ไม่พึ่ง LLM (กฎเหล็ก: ตัวเลขจากสูตร ไม่ให้ LLM แต่ง)
- **Mock ขอบนอก** — Bitkub API + Ollama endpoint = mock/stub ในทุก unit/integration test; เหลือ network จริงไว้แค่ "smoke test" แยก (ไม่อยู่ใน CI gate)
- **เทสต์ behavior ไม่เทสต์ implementation** — เช่น "RSI ของขาขึ้นล้วน -> เข้าใกล้ 100" (property) แทนการ hardcode ค่าทศนิยมจาก lib (กัน test เปราะเมื่อ pandas-ta อัปเวอร์ชัน) — ยกเว้นค่าที่คำนวณมือได้ตรง ๆ (SMA ของค่าคงที่)
- **1 module = อย่างน้อย 1 behavioral test** (เกณฑ์เสร็จ mission); module หัวใจ (ta_advisor, indicators) ใส่ edge case ครบ
- **Invariant test (§11) = กฎเหล็กของระบบ** — ต้องผ่านทุก build ไม่ใช่ optional

---

## 1. Golden fixture — ตัวเลขตายตัวสำหรับ entry/SL/target/RR (หัวใจ deterministic)

> ใช้ชุดนี้เป็น single source สำหรับทุกเทสต์เลขการเงิน — แก้ที่เดียว เทสต์อื่น import ไปใช้

```
สมมุติ ผลจาก indicators (ตายตัว ไม่พึ่ง network):
  current_price (entry) = 100,000 ฿
  ATR(14)               =   2,000 ฿
  k (ATR multiplier)    =   2.0      (อยู่ในช่วง 1.5–2.0 ตาม §3)
  R (reward multiple)   =   2.0      (RR ≥ 2 ตาม §3)

สูตร (Design §3):
  SL     = entry − k·ATR      = 100,000 − (2.0 × 2,000) = 96,000 ฿
  risk   = entry − SL                                   =  4,000 ฿
  target = entry + R·risk     = 100,000 + (2.0 × 4,000) = 108,000 ฿
  RR     = (target − entry)/(entry − SL) = 8,000 / 4,000 = 2.0
```

**Expected ที่ทุกเทสต์ ta_advisor ต้องยืน:** `SL=96,000 · target=108,000 · RR=2.0 · SL < entry < target`

---

## 2. data_provider/bitkub.py — fetcher + rate-limit resilience

| # | Input / สถานการณ์ | Expected behavior |
|---|---|---|
| DP-1 | mock Bitkub คืน OHLCV ปกติ (คู่ THB) | คืน DataFrame คอลัมน์ครบ `open/high/low/close/volume` + ts เรียงเวลาเก่า->ใหม่ |
| DP-2 | เหรียญไม่มีคู่ THB (เช่น mock 404/empty) | คืน error/empty ที่จับได้ (ไม่ throw ดิบ) -> ผู้เรียกข้ามเหรียญนั้นได้ (รับ §9 ข้อ 2) |
| DP-3 | history สั้นกว่าที่ indicator ต้อง (เช่น < 50 แท่ง) | คืนข้อมูลเท่าที่มี + สัญญาณ "ไม่พอ" (ไม่ตัดเงียบ ไม่เติมข้อมูลปลอม) — รับ §9 ข้อ 3 |
| DP-4 | mock ตอบ HTTP 429 | เข้า backoff+retry (รอแล้วลองใหม่) ไม่ crash; เกิน retry -> fail-loud (§4 ชั้น 3) |
| DP-5 | rate limiter (token bucket) | ยิงต่อเนื่องเกินเพดานตัวเอง (~5–10 req/วิ) -> ถูกหน่วง ไม่ทะลุ (§4 ชั้น 2) |
| DP-6 | Bitkub ล่ม (mock connection error) | สลับ fallback (Binance/CoinGecko via CCXT) อัตโนมัติ -> ยังคืนราคาได้ (§4 ชั้น 4) |
| DP-7 | normalize output | ราคา/ปริมาณเป็นชนิดตัวเลข, ไม่มี NaN กลางอนุกรม (เฉพาะหัวอนุกรมที่ indicator ยังไม่เต็ม window เท่านั้น) |

---

## 3. analysis/indicators.py — pandas-ta-classic (RSI/SMA/MACD/vol + ATR/ADX/Bollinger/EMA)

> เทสต์แบบ **property + ค่าที่คำนวณมือได้** เพื่อไม่เปราะกับเวอร์ชัน lib

| # | Input (อนุกรมตายตัว) | Expected |
|---|---|---|
| IND-1 | close = ค่าคงที่ 100 ยาวพอ | `SMA20 == 100`, `EMA20 == 100`, `MACD == 0` (ค่าเดียวกันลบกัน), `RSI` ≈ 50 หรือ NaN (นิยามให้ชัดว่าเลือกแบบไหน) |
| IND-2 | close ขาขึ้นล้วน (เพิ่มทุกแท่ง) | `RSI(14)` เข้าใกล้ 100 (> 90); `MACD > 0` |
| IND-3 | close ขาลงล้วน | `RSI(14)` เข้าใกล้ 0 (< 10); `MACD < 0` |
| IND-4 | high=low=close คงที่ (ผันผวน 0) | `ATR(14) == 0`; Bollinger upper==mid==lower; `ADX` -> 0 หรือ NaN (นิยามให้ชัด) |
| IND-5 | อนุกรมผันผวน > 0 | `ATR > 0`; Bollinger `upper > middle > lower` และ `middle == SMA20` |
| IND-6 | history < window (เช่น 13 แท่งให้ ATR14/ADX14) | indicator นั้นคืน NaN/None เฉพาะช่วงต้น ไม่ throw, ไม่คืนค่าหลอน — รับ §9 ข้อ 3 |
| IND-7 | ครบทุก indicator P1 | output มีคอลัมน์: RSI, SMA20, SMA50, MACD, volume, EMA20, Bollinger(u/m/l), ATR14, ADX14 — ไม่ขาดตัวใด (P1 catalog §3) |
| IND-8 | ค่า ATR ที่ได้ | ป้อนต่อให้ ta_advisor แล้วได้ golden fixture §1 (เชื่อม IND -> TA) |

---

## 4. analysis/ta_advisor.py — entry / target / stop-loss (ATR-based) ⭐ หัวใจ

> P1 = level calculator (entry/SL/target/RR). classifier 6 สภาพ + ranker 1-5-x = **P3** (ไม่อยู่ใน gate นี้ แต่ใส่ TA-7 กันพังตอนข้อมูลกำกวม)

| # | Input | Expected |
|---|---|---|
| TA-1 | golden fixture §1 (entry 100k, ATR 2k, k=2, R=2) | `SL=96,000 · target=108,000 · RR=2.0` (เป๊ะ) |
| TA-2 | ผลลัพธ์ใด ๆ ที่คืน entry/SL/target | invariant `SL < entry < target` เสมอ (long setup) |
| TA-3 | R ที่ตั้งไว้ | `RR ≥ 2.0` ทุกครั้ง (กฎ §3 risk:reward 1:2 ขั้นต่ำ) — ถ้าทำ RR≥2 ไม่ได้จาก resistance จริง -> ลดสถานะเป็น "รอ" ไม่ฝืนออกสัญญาณ |
| TA-4 | k นอกช่วง (เช่น config k=5) | ถูก clamp/ปฏิเสธให้อยู่ 1.5–2.0 (ไม่ปล่อย SL กว้างเพี้ยน) |
| TA-5 | ATR = 0 (ตลาดนิ่ง / IND-4) | ไม่หาร 0, ไม่คืน RR=inf -> degrade เป็น "รอ/no-trade" หรือข้าม (fail-safe) |
| TA-6 | RR แสดงผล | ทุก output มีฟิลด์ RR ติดมาด้วยเสมอ (§3 "แสดง RR ทุกครั้ง") |
| TA-7 | low-volume/unclear (volume ต่ำมาก) | คืน verdict "รอ" (no-trade) ไม่บังคับออก entry (ตาราง §3 แถวสุดท้าย) |
| TA-8 | ตัวเลขทั้งหมด | มาจาก ATR/price (data) — ไม่มี field ตัวเลขใดมาจาก LLM (เชื่อม invariant §11 honest) |

---

## 5. analysis/llm.py — Ollama (LiteLLM) multi-endpoint + A/B model

| # | Input | Expected |
|---|---|---|
| LLM-1 | config default (ไม่มี cloud env) | route ไป Ollama local เท่านั้น — **ไม่มี call ไป paid API** (invariant free-first §11) |
| LLM-2 | เลือก model A (qwen2.5:7b) | route ไป endpoint ของ laptop ตาม model->endpoint map; เลือก typhoon-4b -> PC endpoint (A/B §5) |
| LLM-3 | model ไม่รู้จัก / ไม่อยู่ใน 5 ตัว | error ชัด ไม่เงียบ ๆ ยิงผิด endpoint |
| LLM-4 | LLM ตอบ JSON เพี้ยน/ไม่ครบ | retry/validate -> ถ้ายังพัง คืน fallback ที่ไม่ทำให้ทั้ง analyze ล้ม และ **ไม่แต่งตัวเลขเอง** (§7 ข้อ 6) |
| LLM-5 | endpoint laptop ล่ม (mock timeout) | fail-loud หรือ fallback อีกเครื่อง — ไม่ค้างเงียบ (federated §5) |
| LLM-6 | บทบาท LLM | รับ structured input (สภาพ+ตัวเลข) -> คืน "คำพากย์ไทย" อย่างเดียว; ตัวเลขที่ป้อนเข้า == ตัวเลขที่ออก (LLM ไม่แก้ตัวเลข — §3) |

---

## 6. analysis/analyze.py — วิเคราะห์ 1 เหรียญ -> structured result

| # | Input | Expected |
|---|---|---|
| AN-1 | mock Bitkub fixture + stub LLM | คืน object มีครบ: `verdict, score, entry, target, stop_loss (฿), RR, confidence, sources, disclaimer` |
| AN-2 | result ใด ๆ | ฟิลด์ `disclaimer` มีข้อความ "...ไม่ใช่คำแนะนำการลงทุน" เสมอ (§7 ข้อ 8) |
| AN-3 | result ใด ๆ | entry/target/SL trace กลับ data ได้ (เท่ากับค่าจาก ta_advisor §4 ไม่ใช่จาก LLM) |
| AN-4 | เหรียญ fetch ไม่ได้ (DP-2) | คืนผลสถานะ "วิเคราะห์ไม่ได้/ข้อมูลไม่พอ" ไม่ throw ทั้ง batch ล้ม |
| AN-5 | result ใด ๆ | ไม่มี field/action ใดสั่งซื้อ-ขายจริง (no auto-buy §11) |

---

## 7. output/cache.py — JSON cache + timestamp

| # | Input | Expected |
|---|---|---|
| CA-1 | write payload แล้ว read | คืน payload เดิม + timestamp ที่เขียน |
| CA-2 | อ่าน age | คำนวณ "ล่าสุด N นาที" จาก timestamp ถูกต้อง (mock เวลาปัจจุบัน) |
| CA-3 | data เก่าเกิน TTL | flag stale = true (ให้ dashboard/server รู้ว่าควรยิงใหม่) |
| CA-4 | cache ไฟล์หาย/พัง (JSON corrupt) | คืน empty/None อย่างนุ่มนวล ไม่ crash (สร้างใหม่ได้) |
| CA-5 | read ปกติ | **ไม่ trigger fetch/LLM** — cache อ่านอย่างเดียว (dashboard เร็ว §2) |

---

## 8. output/dashboard.py — HTML (การ์ด + ปุ่ม + A/B selector + อัตโนมือ)

| # | Input | Expected (ตรวจ HTML ที่ render) |
|---|---|---|
| DB-1 | watchlist N เหรียญ | render การ์ดครบ N ใบ |
| DB-2 | การ์ดมีผลวิเคราะห์ | แสดง entry/target/stop-loss **เป็นบาท** + RR (DoD §6) |
| DB-3 | การ์ดมี timestamp | แสดง "ล่าสุด N นาที" |
| DB-4 | A/B model selector | มีตัวเลือกครบ **5 model** (qwen2.5:7b, qwen3:8b, llama3.1:8b, typhoon2.5-qwen3-4b, typhoon2.1-gemma3-12b) |
| DB-5 | ปุ่ม "อัตโนมือ" | มีปุ่ม แต่ **disabled** (มุข P1, wire จริง P5) — ต้อง assert disabled |
| DB-6 | market selector | crypto = on/active; ตลาดอื่น = "coming soon"/disabled |
| DB-7 | ทุกหน้า output | มี **disclaimer** "ไม่ใช่คำแนะนำการลงทุน" มองเห็นได้ (§7 ข้อ 8) |
| DB-8 | การ์ดยังไม่เคยวิเคราะห์ | แสดง "ยังไม่วิเคราะห์" ไม่ใช่ error/หน้าพัง |
| DB-9 | **interactivity wired** (รากบั๊ก P1) | หน้ามี `<script>` (ไม่ใช่ HTML ตาย); ปุ่ม `.analyze` ผูก `data-coin`, มี `.analyze-all`; JS fetch `/analyze/`+`/analyze-all` ส่ง **`engine` + `model`** param, poll `/jobs/`; `<head>` มี `<style>` inline เนื้อ `dashboard.css` (guard ไฟล์หาย → `""` ไม่พัง) |

> **🔒 DoD กันบั๊กซ้ำ (กฎเหล็ก UI-control, รากของบั๊ก P1 demo):** ทุก UI control (ปุ่ม/selector) ต้องมี test พิสูจน์ว่า **ต่อ backend จริง** — render มี `<script>` + param ถึง endpoint (assert บน JS ที่ฝัง + server echo). **ห้าม mark เขียวจากโครง HTML อย่างเดียว** — Phase 1 เช็คแค่โครง HTML (DB-1..8) ไม่เช็ค interactivity → ปุ่ม "วิเคราะห์" เป็น HTML ตายไม่มี client, model selector render แต่ค่าไม่เคยส่ง = dead control. server-side ล็อกด้วย ET-3 (engine echo) + SV model-wire (model echo).

---

## 9. server.py — FastAPI (`/report`, `/analyze/{coin}`, `/analyze-all`)

| # | Request | Expected |
|---|---|---|
| SV-1 | `GET /report` | 200 + ผลจาก cache; **ไม่เรียก LLM/fetch** (อ่าน cache อย่างเดียว) |
| SV-2 | `POST /analyze/{coin}` (coin ใน watchlist) | เริ่ม job; job state `running` -> `done`; cache + timer ถูกอัปเดตหลังเสร็จ |
| SV-3 | `POST /analyze/{coin}` (coin ไม่อยู่ใน watchlist) | 400/404 — ไม่ crash, ไม่ยิง API มั่ว |
| SV-4 | `POST /analyze-all` | trigger ทุกเหรียญใน watchlist; คืน state รวม; เหรียญพังบางตัวไม่ล้มทั้ง batch (เชื่อม AN-4) |
| SV-5 | job state | query ได้ว่า running/done (dashboard poll ได้) |
| SV-6 | endpoint ใด ๆ | **ไม่มี route แตะ Bitkub trading/account (สั่งซื้อขายจริง)** — no auto-buy ระดับ API (§11) |
| SV-7 | `POST /analyze` + `/analyze-all` รับ `model` param | model ไหลถึง `analyze_coin(model=...)` (มิเรอร์ ET-3 engine echo); ละเว้น → `DEFAULT_MODEL` |

---

## 10. Acceptance test — DoD Phase 1 (end-to-end)

> **DoD (Design §6):** "เปิด dashboard กดปุ่มวิเคราะห์ crypto ได้จริง เห็นราคาซื้อ/ขาย/ตัดขาดทุน ฟรี 100%"

| # | Flow (mock Bitkub=golden fixture §1, stub Ollama) | Expected |
|---|---|---|
| AC-1 | start server -> `GET /report` -> render dashboard | หน้าโหลดได้ มีการ์ดเหรียญ |
| AC-2 | `POST /analyze/BTC` -> รอ job done -> `GET /report` | การ์ด BTC โชว์ **entry / target / stop-loss (฿) + RR** ตรง golden fixture (`96,000 / 108,000 / RR 2.0`) |
| AC-3 | ตรวจหน้าผลลัพธ์ | มี disclaimer + แถบ confidence + คำว่า "แนะนำ" (ไม่ใช่ "การันตี") |
| AC-4 | ตลอด flow | ไม่มี call ออก paid API ใด ๆ (ฟรี 100%) |

> หมายเหตุ: ขั้น render จริงในเบราว์เซอร์ตรวจด้วย `agent-browser` (snapshot) ได้ตอน Dex มี dashboard เดินจริง — เป็น manual verify เสริมจาก assert HTML

---

## 11. Invariant tests (กฎเหล็ก — ต้องผ่านทุก build, ไม่ optional)

| # | Invariant | วิธีพิสูจน์ (behavior) |
|---|---|---|
| INV-1 **free-first** | ไม่มี path บังคับ paid API | default config (ไม่มี cloud env) ทั้ง flow analyze -> assert ไม่มี call ไป endpoint cloud/ที่ต้อง key; cloud เปิดได้เฉพาะตั้ง env ชัดเจน (LLM-1) |
| INV-2 **honest** | ทุก output = "แนะนำ ไม่การันตี" + disclaimer | ทุก result/หน้า dashboard มี disclaimer + confidence; **ไม่มี** string "การันตี/รับรองกำไร/ชัวร์" (AN-2, DB-7) |
| INV-3 **no LLM-fabricated numbers** | ตัวเลขสำคัญจากสูตร ไม่ใช่ LLM | ป้อน LLM stub ที่คืนตัวเลขมั่ว -> ตัวเลขใน result ยังเท่าค่าจากสูตร (TA-8, LLM-6) |
| INV-4 **no auto-buy** | ไม่มี path ส่งคำสั่งซื้อขายจริงใน P1 | ไม่มีโค้ดเรียก Bitkub trading endpoint; ปุ่ม "อัตโนมือ" disabled (SV-6, DB-5) |
| INV-5 **deterministic numbers** | เลขการเงินไม่พึ่ง network/LLM | ทุกเทสต์เลข (§4) รันด้วย fixture ตายตัว ไม่มี network call (รันซ้ำได้ผลเดิม) |

---

## 12. สรุป coverage map (เช็กกับ mission DoD)

- ✅ ครบทุก module Phase 1 มี ≥1 behavioral test: data_provider(§2), indicators(§3), ta_advisor(§4), llm(§5), analyze(§6), cache(§7), dashboard(§8), server(§9)
- ✅ acceptance test ตรง DoD "กดปุ่ม -> เห็น entry/target/SL(฿)+RR" (§10)
- ✅ เลขสำคัญ deterministic fixture ไม่พึ่ง network (§1, INV-5)
- ✅ invariant กฎเหล็ก: free-first / honest / no-auto-buy / no-LLM-numbers (§11)
- ✅ **cross-check 2 engine ตรงกันใน tolerance (§13) + ปุ่มสลับ engine (§14)** — ใช้ซุปสำเร็จ (pandas-ta-classic) เป็น oracle ตรวจสูตรเคี่ยวเอง (plain pandas)

---

## 13. Cross-check — 2 indicator engine ต้องให้เลขตรงกัน (oracle parity) ⭐ คุณค่าหลัก

> **ทำไม:** มี 2 engine คำนวณ indicator ชุดเดียวกัน — `pandas` (เคี่ยวเอง, primary, `analysis/indicators.py`) vs `pandas-ta-classic` (ซุปสำเร็จ, oracle, `analysis/indicators_ta.py`). ป้อน **OHLCV เดียวกัน** ทั้งคู่ต้องได้เลข **ตรงกันใน tolerance** หลัง warmup. ผิด tolerance = **เจอ bug ทันที** (มักอยู่ที่สูตรเคี่ยวเอง) → นี่คือเหตุผลที่เจ้าของอยากได้ 2 engine
>
> **🚦 จุดยืน QA (อ่านก่อน):** cross-check fail = **ความผิดปกติจริงต้องสืบ ไม่ใช่สัญญาณให้ไป "ขยาย tolerance"**. ลำดับสืบ: (1) engine ไหนเพี้ยนจากค่าคำนวณมือ (เทียบ golden §1 + property §3 — golden fixture คือผู้ตัดสินสุดท้าย, lib เป็น oracle แต่ไม่ใช่พระเจ้า มี quirk ตามเวอร์ชันได้) → แก้ engine นั้น (2) ถ้า 2 engine ถูกทั้งคู่แต่ algo seeding ต่างกันจริง (Wilder seed) → ค่อยปรับ tolerance ตาม §13.6 calibration. **ห้ามขยาย tolerance มั่วเพื่อให้ผ่าน**

### 13.1 Field ที่เทียบ (จาก `compute()` cols + `summarize()` dict)

เทียบ **2 ระดับ**: (A) คอลัมน์ indicator ที่แถวสุดท้าย, (B) ค่า scalar ที่ `summarize()` คืน (= สิ่งที่ dashboard ใช้จริง), (C) downstream หลังป้อน ta_advisor.

- **(A) คอลัมน์ (10 field):** `RSI, SMA20, SMA50, EMA20, MACD, BB_upper, BB_mid, BB_lower, ATR14, ADX14` — ชื่อคอลัมน์ตรงกันทั้ง 2 engine แล้ว (มี smoke parity ใน `indicators_ta.py __main__`)
- **(B) summarize scalars:** `price, atr, rsi, volume_ok, bars`
- **(C) downstream ta_advisor:** ป้อน summarize ของแต่ละ engine → `SL, target, RR, entry`

### 13.2 Tolerance ต่อ field — ใช้ `np.isclose(a, b, rtol, atol)` (atol จับเคสค่าใกล้ 0 เช่น MACD)

> เกณฑ์ผ่าน 1 field 1 แถว = `np.isclose(engine1, engine2, rtol, atol)` เป็น True. แยก 2 ชั้น: **EXACT-algo** (algo เดียวกันเป๊ะ — ต่าง = bug) vs **converge** (seeding ต่างได้ — ลู่เข้าหลัง warmup)

| field | rtol | atol | ชั้น | เหตุผล |
|---|---|---|---|---|
| `price` / summarize.price | — | **0 (เป๊ะ)** | EXACT | close แท่งสุดท้าย input เดียวกัน |
| `SMA20` `SMA50` `BB_mid` | 1e-9 | 1e-6 | EXACT-algo | rolling mean เหมือนกันเป๊ะ (const close=100 → 100.0 ทั้งคู่) |
| `BB_upper` `BB_lower` | 1e-9 | 1e-6 | EXACT-algo | **สมมุติ ddof=0 ทั้งคู่** (engine1 ใช้ `std(ddof=0)`); ถ้า fail = pandas-ta ใช้ ddof≠0 → ต่าง ~2.6% = bug จริง ให้จูน engine ไม่ใช่ tolerance |
| `EMA20` | 1e-3 | 1e-6 | converge | seed ต่าง (first-value vs SMA-seed) ลู่เข้าเร็ว (α=2/21) |
| `MACD` | 1e-3 | **1e-3** | converge | ผลต่าง 2 EMA → ใกล้ 0 ได้ ต้องมี atol floor |
| `RSI` / summarize.rsi | 1e-2 | **0.5** | converge | Wilder seed ต่าง; RSI bound 0–100 → atol abs มีความหมาย |
| `ATR14` / summarize.atr | 1e-2 | 1e-6 | converge | Wilder seed ต่าง |
| `ADX14` | **2e-2** | **1.0** | converge | **field เสี่ยงสุด** — double smoothing (DX แล้วค่อย smooth) + DM zeroing convention ต่าง; tolerance หลวมสุด |
| summarize.`volume_ok` | — | **bool เป๊ะ** | EXACT | algo median เดียวกัน |
| summarize.`bars` | — | **int เป๊ะ** | EXACT | = `len(df)` |
| downstream `entry` | — | **0 (เป๊ะ)** | EXACT | = price |
| downstream `RR` | — | **1e-9 (เป๊ะ)** | EXACT | RR = R เสมอ (ไม่ขึ้นกับ atr — `R·k·atr/(k·atr)=R`) ทั้ง 2 engine ต้องได้ R เดียวกัน |
| downstream `SL` `target` | 1e-2 | k×(atol ของ ATR) | converge | ผูกกับ atr ล้วน (`SL=entry−k·atr`); รับ rel จาก ATR |

### 13.3 Warmup — ตัด NaN/ช่วงต้นทิ้งก่อนเทียบ (กัน false-fail)

- **fixture ต้องยาว ≥ 200 แท่ง** (ครอบ SMA50 + ลู่เข้าของ Wilder/EMA seed; ADX double-smooth ต้องการ history ยาวสุด)
- **เทียบเฉพาะแถวที่ผ่าน warmup** = แถวที่ทั้ง 2 engine ไม่ใช่ NaN. **contract หลัก = แถวสุดท้าย (`iloc[-1]`)** เพราะ dashboard ใช้แค่แท่งล่าสุด (`summarize` = `iloc[-1]`) → ตรงกับ production. **robustness เสริม:** 20 แถวสุดท้ายควรผ่าน tolerance เดียวกันด้วย (จับ off-by-one/หลุด window)
- **precondition:** ก่อนเทียบแถวสุดท้ายของ fixture ปกติ (uptrend/downtrend/volatile) → assert ทั้ง 2 engine **ไม่ NaN** ที่แถวนั้น (200 แท่ง >> ทุก window จึงเต็มแน่)

### 13.4 NaN parity (กฎเหล็กของ cross-check)

ในช่วงที่เทียบ: field ใด **NaN ใน engine1 ⟺ NaN ใน engine2** เสมอ. ถ้าข้างหนึ่ง NaN อีกข้างเป็นเลข (แถวเดียวกัน หลัง warmup) → **FAIL** (สูตรจัดการ window/undefined ไม่ตรง). ใช้กับเคส edge:
- **const close=100:** `RSI` NaN ทั้งคู่ (flat → undefined), `SMA/EMA==100`, `MACD==0`, `ATR==0`, `ADX` NaN-or-0 → นิยาม parity ให้ตรง (ทั้งคู่ NaN **หรือ** ทั้งคู่ 0 — ไม่ปนกัน)
- **high=low=close คงที่ (ผันผวน 0):** `ATR==0` ทั้งคู่, BB collapse (u==m==l) ทั้งคู่, `ADX` undefined ทั้งคู่ (เชื่อม IND-4)

### 13.5 Fixtures (reuse + ขยายความยาว)

ใช้ชุดเดียวกับ §1/§3 แต่ **ขยายให้ ≥ 200 แท่ง** แล้วป้อน OHLCV ตัวเดียวกันเข้าทั้ง 2 engine:
- **golden §1** (เชื่อม downstream ta_advisor)
- **uptrend / downtrend / volatile** (เนื้อหลักของการเทียบเลข — 8 converge field)
- **const close=100** (EXACT + NaN parity)
- **flat OHLC** (ATR=0 / BB collapse / ADX undefined parity)

### 13.6 Calibration (จังหวะเดียว ตอน Dex รันครั้งแรก — ยืนยัน tolerance ไม่ใช่เดา)

ตาราง §13.2 คือ **contract เริ่มต้น** (Dex implement ได้เลยไม่ต้องถาม). ตอนรันจริงครั้งแรกบน fixture `volatile`: log **max rel/abs diff ต่อ field หลัง warmup** ออกมา 1 ครั้ง —
- diff ที่วัดได้ **อยู่ใต้ tolerance §13.2 พอควร** → ใช้ตามตาราง ปิดงาน
- diff **เกิน** field ใด → **อย่ารีบขยาย** ทำตามจุดยืน §13 (สืบว่า engine ไหนผิดเทียบ golden/property ก่อน). ถ้ายืนยันแล้วว่าเป็น seeding ต่างจริง (ไม่ใช่ bug) → ตั้ง tolerance = `max(observed×2, floor ในตาราง)` แล้ว**บันทึกเหตุผลกำกับใน test** (เช่น ADX อาจต้องถึง rel 5e-2 — log ให้เห็น ไม่เงียบ)

### 13.7 Test cases สรุป

| # | Input (2 engine, OHLCV เดียวกัน, ≥200 แท่ง) | Expected |
|---|---|---|
| CC-1 | uptrend fixture | ทุก field (A) แถวสุดท้าย `np.isclose` ผ่าน tolerance §13.2 |
| CC-2 | downtrend fixture | เหมือน CC-1 |
| CC-3 | volatile fixture | เหมือน CC-1 + เป็นชุด calibration §13.6 |
| CC-4 | const close=100 | EXACT-algo field เท่ากันเป๊ะ; RSI NaN ทั้งคู่; MACD==0 ทั้งคู่; NaN parity §13.4 |
| CC-5 | flat OHLC (ผันผวน 0) | ATR==0 ทั้งคู่; BB collapse ทั้งคู่; ADX undefined parity |
| CC-6 | golden §1 → summarize ทั้ง 2 engine → ta_advisor | `entry` เป๊ะ, `RR` เป๊ะ (=R), `SL/target` ผ่าน tolerance downstream §13.2; ทั้งคู่ยืน invariant `SL<entry<target` (เชื่อม TA-1/TA-2) |
| CC-7 | summarize ทั้ง 2 engine (fixture ใดก็ได้ ≥200) | `price` เป๊ะ, `bars` เป๊ะ, `volume_ok` เป๊ะ, `atr/rsi` ผ่าน tolerance; `rsi==None` parity (None ⟺ None) |
| CC-8 | 20 แถวสุดท้าย (robustness, fixture ปกติ) | ทุกแถวผ่าน tolerance เดียวกับ CC-1 (จับ off-by-one) |

---

## 14. Engine-toggle acceptance — ปุ่มสลับ engine บน dashboard

> มิเรอร์ A/B model selector (DB-4) แต่เป็น **indicator engine selector**. seam ฝั่ง code มีแล้ว: `analysis/engines.py` (`ENGINE_FNS` 2 ตัว + `resolve(key)` fallback → `DEFAULT_ENGINE`). acceptance นี้คุม **(ก) selector บนหน้า + (ข) สลับแล้วเปลี่ยน engine ที่คำนวณจริง + (ค) invariant ไม่หลุดทั้ง 2 engine**
>
> **ปม assertion (ส่งต่อ Dex):** การ assert "สลับแล้วเปลี่ยน engine จริง" ต้องไม่พึ่งค่า float (เพราะ 2 engine ตรงกันใน tolerance อยู่แล้ว — ดูแทบไม่ออก). ให้ **result echo `engine` key ที่ resolve ได้** (เพิ่ม field `engine: "pandas"|"pandas-ta-classic"` ใน result/analyze output) → test assert ที่ field นี้ + ที่ HTML data-attribute. นี่คือ behavioral hook ที่ทำให้ ET-3 ตรวจได้แน่นอน

| # | Input | Expected (assert ระดับ HTML + behavior) |
|---|---|---|
| ET-1 | render dashboard | มี **engine selector** ตัวเลือก **2 ตัวพอดี**: `pandas` (label "เคี่ยวเอง") + `pandas-ta-classic` (label "ซุปสำเร็จ"); **default selected = `pandas`** (assert `selected`/default value ใน HTML) — มิเรอร์ DB-4 |
| ET-2 | ไม่ส่ง engine param (default path) | server resolve → `indicators.summarize` (plain pandas); ตรงกับ `engines.resolve(None) == ENGINE_FNS[DEFAULT_ENGINE]` (config `DEFAULT_ENGINE="pandas"`) |
| ET-3 | เลือก `pandas-ta-classic` → analyze | engine ที่**คำนวณจริงเปลี่ยน** → result echo `engine=="pandas-ta-classic"` + การ์ด/HTML แสดง engine นี้ (ต้องเปลี่ยน "ตัวคำนวณ" ไม่ใช่แค่ label) |
| ET-4 | engine key มั่ว/ไม่รู้จัก (เช่น `?engine=foo`) | fallback → default `pandas` ไม่ crash (มิเรอร์ `resolve()` `.get(key, default)`); result echo `engine=="pandas"` |
| ET-5 | invariant ใต้ **ทั้ง 2 engine** | honest (disclaimer + "แนะนำ" ไม่ "การันตี") / no-auto-buy / no-LLM-numbers (§11) ผ่านทั้ง `pandas` และ `pandas-ta-classic`. **สลับ engine ห้าม bypass invariant ใด** (รัน INV-2/INV-3/INV-4 ซ้ำ 2 รอบ engine ละรอบ) |
| ET-6 | coin เดียว วิเคราะห์ด้วย 2 engine แล้วเทียบ | end-to-end `entry/SL/target/RR` ตรงกันใน tolerance §13 (downstream §13.2) — นี่คือ **คุณค่าที่เจ้าของอยากเห็นบนจอ**: 2 engine ยืนยันกันเอง (ผูก ET กลับ §13/CC-6) |
| ET-7 | การ์ด/หน้าผล (compare view) | แสดงชัดว่าเลขมาจาก engine ไหน (ผู้ใช้เห็น A vs B); ถ้าโชว์เทียบ 2 ฝั่ง → ทั้งสองชุดเลขมองเห็นได้ และต่างกันไม่เกิน tolerance §13 (ถ้าต่างเกิน = เตือน mismatch ให้เห็น ไม่ซ่อน) |

> **ขอบเขต UI (กันทำเกิน):** §14 คุม *contract ที่ตรวจได้* (selector มีจริง / default ถูก / สลับแล้ว engine เปลี่ยน / fallback ปลอดภัย / invariant ยืน / echo engine). **รูปทรง/เลย์เอาต์ side-by-side เป็นของ Sara+Dex** — assert แค่ "เลข 2 ชุดปรากฏ + ระบุ engine + อยู่ใน tolerance" พอ ไม่ผูกกับ DOM โครงตายตัว. ขั้น render จริงตรวจด้วย `agent-browser` เสริม assert HTML ได้ตอน dashboard เดิน (เหมือน §10 หมายเหตุ)

**หมายเหตุส่งต่อ Rey/Dex:**
- classifier 6 สภาพ + ranker 1-5-x = **P3** (เลื่อนออกจาก gate P1 ตาม Design §6) — TEST_PLAN นี้คุมแค่ level calculator ของ ta_advisor; TA-7 กันเคสกำกวมไว้แล้ว
- ค่าคงที่ `k` (1.5–2.0) และ `R` (≥2) ควรมาจาก config ตัวเดียว — เทสต์ TA-4 บังคับ clamp; ถ้า Dex ออกแบบให้ปรับ k ตามผันผวนจริง (§3) ให้คง invariant `SL<entry<target` + `RR≥2`
- ถ้า spike P0 ของ Dex พบว่า Bitkub ไม่มี OHLCV ผ่าน CCXT (ใช้ REST แทน) — test design นี้ไม่กระทบ (contract เดียวกัน DP-1)

---
---

# TEST_PLAN — AITrade Phase 2 · Step 1 (News/Sentiment Scout — data spine)

> **ผู้ออกแบบ:** Veda (QA) · mission `m-20260622-p2-veda-testplan`
> **สัญญากลาง (source of truth) ->** `P2_GATE.md` (frozen by Rey 2026-06-22) · canonical design = `Design.md §6/§7`
> **ขอบเขตรอบนี้ = Step 1 เท่านั้น:** `news/sources/{reddit,hn}.py` (tier1) + `news/engagement.py` + `news/scout.py` (เขียน cache กลาง) + `news/store.py` (read contract). **ยังไม่ออกแบบ test ของ Step 2 (sentiment LLM/dashboard card) และ Step 3 (SearXNG/RSS/agent-browser)** — ดูหมายเหตุ "future" ท้ายส่วน
>
> **นี่คือ test DESIGN ไม่ใช่ test code** — Dex แปลงเป็น `test_*.py` แบบ TDD (red->green) เอง. **Veda ไม่เขียน production code และไม่เขียนไฟล์ `test_*.py`**
> prefix ใหม่ ไม่ชนของเดิม: **NS-** (scout/ingest+sources), **ENG-** (engagement), **STORE-** (read contract), **P2INV-** (invariants P2)

## P2.0 หลักการ (ต่อจาก §0 — บังคับเหมือนเดิม)

- **ไม่ยิง net จริง** — source fetcher รับ `session=` (เลียน `bitkub.fetch_ohlcv(session=...)`); test ป้อน **fixture JSON** (Reddit `.json` / HN Algolia) ผ่าน `FakeSession`/`FakeResp` (เลียน `test_data_provider_bitkub.py`)
- **เวลา = inject** — ทุกเคสที่แตะ window/age/stale ป้อน `now=` ตายตัว (เลียน `cache.age_minutes(now=...)`) — ห้ามพึ่งนาฬิกาจริง (deterministic)
- **reuse ไม่สร้างใหม่** — cache = `output/cache.py` เดิม (`write`/`read`/`is_stale`), throttle = `data_provider/base.TokenBucket` เดิม. test ต้องพิสูจน์ว่า reuse จริง ไม่ทำ cache/limiter ซ้อน (ponytail)
- **soft-fail เป็น contract ไม่ใช่ความบังเอิญ** — degrade/แตก/หาย/stale ทุกเส้นต้องมีเคสยืนยันว่า "ไม่ throw" ชัด ๆ
- **idiom คืนค่าล้มเหลว = `None`** (เลียน `bitkub` ที่คืน `None` เมื่อ unavailable) — แยกจาก `[]` (รันสำเร็จแต่ไม่มีข่าว) ดู NS-6 (จุดนี้คือหัวใจที่ทำให้ `fetched_sources` ซื่อสัตย์ได้)

---

## P2.1 news/sources/{reddit,hn}.py — source fetcher (tier1, inject session)

> สัญญา 1 ฟังก์ชันต่อ source: `fetch(session=None, bucket=None, ...) -> list[item] | None`. คืน `list` (อาจว่าง) เมื่อรันสำเร็จ, คืน `None` เมื่อ "ล่ม" (net error/parse พัง/non-200). item ต้องมาในรูป schema กลาง §2 ของ `P2_GATE.md` ครบทุก field (engagement_score เติมทีหลังที่ engagement.py ได้ แต่ field อื่นครบตั้งแต่ source)

| # | Input / สถานการณ์ | Expected behavior |
|---|---|---|
| NS-1 | reddit `.json` fixture ปกติ (inject session) | คืน `list[item]`; แต่ละ item มี field ครบ: `id, source="reddit", title, url, author, created_utc, engagement(int ดิบ), coins[list], snippet(str)` |
| NS-2 | id ของ reddit | รูป `"reddit:<native_id>"` (dedupe key เสถียร §2); hn → `"hn:<objectID>"` |
| NS-3 | **url ทุก item** | ทุก item ที่ปล่อยออกมา **มี `url` ไม่ว่าง** (Design บังคับ §7.3); item ดิบที่ไม่มี url → **ข้าม ไม่ปล่อย item url ว่าง** ออกมา |
| NS-4 | hn Algolia fixture | คืน item: `id="hn:<objectID>"`, `engagement = points`, `created_utc` จาก `created_at_i`, `url` จาก `url` (หรือ permalink ถ้า url null) |
| NS-5 | ไม่มี network จริง | fetcher รับ `session=` และใช้มันยิงเท่านั้น; import โมดูลไม่ยิง net (ไม่มี request ตอน import) — assert ด้วย session ที่ boom ถ้าถูกเรียกผิดทาง |
| NS-6 | source ล่ม: non-200 / connection error / JSON พัง | คืน **`None`** (ไม่ throw) — แยกชัดจาก `[]`; นี่คือสัญญาณ "ล่ม" ให้ scout ตัดออกจาก `fetched_sources` (เลียน idiom `bitkub` คืน None) |
| NS-7 | throttle (Reddit ~10 req/min) | fetcher ใช้ `TokenBucket` (inject `bucket=`) → ยิงรัวเกินเพดาน → ถูกหน่วง ไม่ทะลุ (เลียน DP-5); bucket แยกต่อ source (Reddit เพดานคนละตัวกับ HN) |
| NS-8 | coins tagging | item พูดถึงเหรียญใน `WATCHLIST` (เช่น "BTC"/"Bitcoin") → `coins` มี `"BTC"`; ไม่พูดถึงเหรียญใด → `coins=[]` (ยังเก็บ item ไว้ แต่ไม่เข้า `by_coin`) |
| NS-9 | snippet | เป็น `str` ความยาวจำกัด (มี cap เช่น ≤ N ตัวอักษร) — **ไม่ใช่ full article scrape** (Design: snippet สั้นให้ LLM อ่าน §2); ไม่มี HTML tag ดิบ |

## P2.2 news/scout.py — orchestrator (รวม source → engagement → dedupe → เขียน cache กลาง)

> `scout(session=None, now=None, cache_dir=None, sources=...) -> payload` แล้วเขียนผ่าน `cache.write(news_path, payload, now)`. **degrade-aware:** ล้มบาง source ไม่ล้มทั้ง run

| # | Input / สถานการณ์ | Expected behavior |
|---|---|---|
| NS-10 | run ปกติ (reddit+hn fixture) | เขียนไฟล์ที่ `news_path(cache_dir)` (default `config.NEWS_CACHE`) ผ่าน `cache.write` → อ่านกลับได้ wrapper `{ts, payload}` (reuse cache.py จริง ไม่เขียน writer ใหม่) |
| NS-11 | payload schema | มีครบ: `items[]`, `by_coin{}`, `window_days==30`, `fetched_sources[]`; **ทุก item มี 9 field ครบ** + `engagement_score(float)` ถูกเติมแล้ว (ผ่าน engagement.py) + **`url` ทุก item** (ผูก P2INV-3) |
| NS-12 | by_coin index | `by_coin["BTC"]` = รายการ `id` ของ item ที่ `coins` มี BTC พอดี (ครบ-ไม่เกิน); ทุก id ใน by_coin **มีอยู่จริงใน items** (ไม่มี id ลอย) |
| NS-13 | dedupe by id | item id ซ้ำ (ข้าม source / ดึงซ้ำหน้า) → เหลือ **1 ตัว** ใน items; tiebreak = เก็บตัว `engagement` สูงสุด (ระบุกฎชัด ไม่สุ่ม) |
| NS-14 ★ | **degrade — 1 source ล่ม** | reddit คืน `None` (ล่ม), hn คืน list → scout **ยังเขียน cache** ด้วย item ของ hn, `fetched_sources == ["hn"]` (ไม่มี reddit), **ไม่ throw** ทั้ง run |
| NS-15 | **ทุก source ล่ม** (ทุกตัวคืน None) | **ไม่ทับ cache เดิมที่ดีอยู่** (preserve last-good) → ของเก่ายังอ่านได้; `fetched_sources` รอบนั้นต้องไม่โกหกว่ามีของใหม่. ⚠️ *ดู Risk #2 — พฤติกรรม "ทุกตัวล่ม" เป็น decision ต้องยืนยัน Rey/Dex* |
| NS-16 ★ | **fetched_sources ซื่อสัตย์** | source ที่รัน "สำเร็จแต่ได้ 0 ข่าว" (คืน `[]`) → **อยู่** ใน fetched_sources; source ที่ "ล่ม" (คืน `None`) → **ไม่อยู่**. เคส: reddit=`[]`, hn=`[items]` → `fetched_sources==["reddit","hn"]` (ต่างจาก NS-14 ที่ reddit ล่มจริง) |

## P2.3 news/engagement.py — 30-day window + cap 3/author + normalize (pure, inject now)

> `score(items, now=None, window_days=30, cap_per_author=3) -> list[item+engagement_score]` — ฟังก์ชันบริสุทธิ์ ไม่ยิง net ไม่พึ่งนาฬิกาจริง

| # | Input | Expected |
|---|---|---|
| ENG-1 | item อายุ > 30 วัน (`created_utc < now - 30·86400`) | ถูกตัดทิ้ง; item ในกรอบ 30 วันเก็บไว้. **boundary:** อายุ == 30 วันพอดี → เก็บ (`<=` ขอบใน) — ระบุกฎขอบให้ตรง (ดู Risk #5) |
| ENG-2 | author เดียวมี > 3 item ในกรอบ | เหลือ **≤ 3 item/author** (เก็บ engagement สูงสุด 3 ตัว, ที่เหลือทิ้ง) — กัน 1 คนสแปมท่วม signal |
| ENG-3 | engagement_score | **property test (ไม่ hardcode float):** item ที่ raw `engagement` สูงกว่า (อายุเท่ากัน) → `engagement_score` ไม่น้อยกว่า (monotonic); ถ้าสูตรถ่วงเวลา → item ใหม่กว่า (raw เท่ากัน) score ไม่น้อยกว่า |
| ENG-4 | items = [] | คืน `[]` ไม่ crash |
| ENG-5 | cap × window ลำดับ | นับ cap **หลัง** ตัด window แล้ว — item นอกกรอบไม่นับเข้าโควตา 3/author (กันตัด item ดีในกรอบเพราะ item เก่านอกกรอบ) |
| ENG-6 | input เดิม + now เดิม | ผลเท่าเดิมทุกครั้ง (deterministic, ไม่มีสุ่ม/เวลา/net) |
| ENG-7 | item `author=None` | **ไม่จับ None ทุกตัวยุบเป็น author เดียว** แล้ว cap ทิ้งมั่ว — None ได้รับยกเว้น cap (แต่ละตัวอิสระ). ⚠️ *ดู Risk #4 — ยืนยันกฎ None* |

## P2.4 news/store.py — read contract (อ่านอย่างเดียว ให้ฝั่ง analysis)

> `read_news(coin=None, cache_dir=None, now=None, ttl_min=None) -> list[item]` · `news_path(cache_dir=None) -> Path` · `meta(cache_dir=None) -> dict`. soft-fail เหมือน `cache.read` — **ไม่ throw ไม่ trigger fetch**

| # | Input | Expected |
|---|---|---|
| STORE-1 | `read_news()` (coin=None), cache ปกติ | คืน **ทุก item** ใน payload (list) |
| STORE-2 | `read_news("BTC")` | คืนเฉพาะ item ที่ `id ∈ by_coin["BTC"]` (กรองผ่าน index ไม่สแกนทั้งก้อน) |
| STORE-3 | `read_news("BTC")` แต่ไม่มี BTC ใน by_coin | คืน `[]` (ไม่ KeyError) |
| STORE-4 ★ | cache ไฟล์หาย | คืน `[]` (soft-fail; `cache.read`→None→`[]`) — **ไม่ throw, ไม่ยิง fetch** |
| STORE-5 | cache พัง (JSON corrupt) | คืน `[]` (soft-fail) |
| STORE-6 | cache stale (age > `ttl_min`, inject now) | คืน `[]` (ของเก่าเกิน TTL = ถือว่าไม่มีข่าว ตามสัญญา §3) — ใช้ `cache.is_stale`; ระบุ default `ttl_min` มาจาก config (ดู Risk #3) |
| STORE-7 ★ | read ปกติ | **ไม่ trigger fetch/LLM/net** (เลียน CA-5) — assert ไม่มี import/เรียก `news.sources` ในเส้น read |
| STORE-8 | `meta()` | คืน `{ts, age_min, fetched_sources, window_days}`; cache ไม่มี → `{}` |
| STORE-9 | `news_path(cache_dir=None)` vs ระบุ dir | None → `config.NEWS_CACHE`; ระบุ dir → `<dir>/news.json` |
| STORE-10 | by_coin มี id ที่ไม่อยู่ใน items (index ลอย) | `read_news("BTC")` ข้าม id ลอยอย่างนุ่มนวล (ไม่ KeyError) — robustness ต่อ cache เพี้ยน |

## P2.5 Invariant tests P2 (กฎเหล็ก — ผ่านทุก build ไม่ optional)

| # | Invariant | วิธีพิสูจน์ (behavior) |
|---|---|---|
| P2INV-1 ★ **single-owner ingest** | analysis ไม่ scrape เอง | ไฟล์ใต้ `analysis/` **ห้ามมี import `news.sources`/`requests`** ในเส้น sentiment (สแกน import แบบ static/AST — เลียนสไตล์ INV) |
| P2INV-2 **free-first** | ไม่มี endpoint จ่ายเงิน/X | source ทุกตัวยิงเฉพาะ Reddit `.json` / HN Algolia (Step1); **ไม่มี X(Twitter)/SerpAPI/Tavily/premium**; ไม่ต้องใช้ API key — assert ผ่าน `config.is_paid_endpoint` (เหมือน §4.1 P2_GATE) |
| P2INV-3 ★ **url ทุก item** | Design บังคับเก็บ url ทุกข่าว | ทุก item ใน payload ที่ scout ผลิต (และจาก fixture ทุกแบบ) มี `url` ไม่ว่าง (umbrella NS-3/NS-11) |
| P2INV-4 **degrade ไม่ล้ม run** | source ล่มไม่ทำทั้ง run พัง | scout ที่ source ล่มชุดใดก็ได้ **ไม่ throw**; cache คงสภาพถูกต้อง (เขียนเท่าที่ได้ หรือ preserve last-good); `fetched_sources ⊆ sources ที่ลองจริง` (umbrella NS-14/15/16) |
| P2INV-5 **read soft-fail** | read_news ไม่ throw ทุกสภาพ cache | cache หาย/พัง/stale/ลอย → worst case `[]` เสมอ (umbrella STORE-4/5/6/10) |
| P2INV-6 **no real net in tests** | test ทุกตัว inject | guard test: monkeypatch `requests`/session ให้ boom เมื่อถูกเรียกตรง → ชุด NS/ENG/STORE ยังเขียว (พิสูจน์ว่าทุกเส้น inject จริง ไม่หลุดยิง net) |
| P2INV-7 **dedupe stable** | ไม่มี id ซ้ำใน payload | ทุก payload ที่ scout ผลิต → `len(ids) == len(set(ids))` (umbrella NS-13) |
| P2INV-8 ★ **fetched_sources ซื่อสัตย์** | สะท้อนความจริง | source อยู่ใน `fetched_sources` ก็ต่อเมื่อ "รันจบไม่ error" (คืน list ไม่ใช่ None) — ไม่ใช่แค่ "ลองยิง" (ผูก NS-16) |

---

## P2.6 สรุป coverage + ช่องโหว่/ความเสี่ยงที่ต้องเตือน Dex

**Coverage map (ผูกกับ DoD ใน mission):** ★ single-owner ingest → P2INV-1 · ★ cache schema ครบ + `url` ทุก item → NS-11/P2INV-3 · engagement 30-day + cap 3/author → ENG-1/2/5 · dedupe by id → NS-13/P2INV-7 · ★ degrade ไม่ล้ม run + fetched_sources ตรงจริง → NS-14/15/16, P2INV-4/8 · free-first → P2INV-2 · `read_news()` soft-fail `[]` (หาย/พัง/stale) → STORE-4/5/6, P2INV-5 · throttle TokenBucket → NS-7 · TDD inject session/fixture ไม่ยิง net → P2.0, P2INV-6

**⚠️ ความเสี่ยง/decision ที่อยากให้ Rey เคาะหรือ Dex ระวัง (จุดที่สัญญายังกำกวม):**

1. **fetcher ต้องแยก "ล่ม" (`None`) ออกจาก "ไม่มีข่าว" (`[]`)** — ถ้า fetcher กลืน error เป็น `[]` หมด → `fetched_sources` จะ **โกหก** (รายงานว่า source รันสำเร็จทั้งที่ล่ม) และ degrade ตรวจไม่ได้. **แนะนำ:** ยึด idiom `bitkub` (คืน `None` เมื่อ unavailable). ผูกกับ NS-6/16, P2INV-8 — จุดนี้คือหัวใจที่ทำให้ §7.5/§7.7 ของ P2_GATE ทดสอบได้จริง
2. **"ทุก source ล่ม" ควรทับ cache เดิมไหม?** mission พูดชัดแค่ "1 source ล่ม → เขียนเท่าที่ได้". กรณี **ศูนย์ source สำเร็จ** กำกวม — ถ้าเขียน `items:[]` ทับ จะ **ลบ cache ดีของเมื่อกี้ทิ้ง** (dashboard เด้งเป็น "ไม่มีข่าว" ทั้งที่เพิ่งมี). NS-15 ออกแบบเป็น **preserve last-good** (ปลอดภัยกว่า) — **ขอ Rey ยืนยัน** ว่าเอาแบบ preserve หรือยอมเขียน empty
3. **stale → `[]` แต่ meta() ควรยังโชว์ ts** — สัญญา §3 ให้ read_news คืน `[]` ตอน stale (STORE-6) ถูกแล้ว แต่ถ้า outage ยาว dashboard จะขึ้น "ไม่มีข่าว" ทั้งที่มีของเมื่อวาน → **แนะนำ:** `meta()` ยังคืน `ts/age_min/fetched_sources` ได้แม้ stale (STORE-8 แยกจาก read_news) เพื่อให้การ์ดพูดได้ว่า "ข่าวเก่า N นาที" แทนที่จะเงียบ. + ต้องนิยาม **default `ttl_min`** มาจาก config (กี่ชั่วโมงถึงเรียก stale)
4. **author=None ห้ามยุบเป็นคนเดียว** — ถ้า cap 3/author ใช้ `None` เป็นคีย์เดียว → โพสต์ไม่ระบุชื่อจากคนละคนจะถูกหั่นเหลือ 3 มั่ว (ENG-7). **แนะนำ:** None ยกเว้น cap หรือใช้ `id` เป็นคีย์รอง — ขอ Dex ระบุ
5. **boundary window 30 วันพอดี** — `<` หรือ `<=`? (ENG-1) เลือกอันใดอันหนึ่งแล้วล็อกใน test ให้ตรง — กัน off-by-one ที่ตัดข่าวขอบทิ้งโดยไม่ตั้งใจ
6. **coins tagging false-positive** — match แบบ substring เสี่ยง ("ADA" ไป match กลางคำ, "BNB" ในคำอื่น). **แนะนำ:** match แบบ word-boundary + ใช้คู่ (symbol + ชื่อเต็ม เช่น BTC/Bitcoin) จาก WATCHLIST; NS-8/NS-12 จะจับ regression ตรงนี้ถ้า Dex ใส่ fixture ที่มีคำลวง
7. **throttle ต้องแยก bucket ต่อ source** — Reddit `.json` ~10 req/min คนละเพดานกับ HN Algolia; อย่าใช้ bucket ก้อนเดียวคุมทั้งคู่ (NS-7)

**Future (ไม่อยู่ใน gate Step 1 — ระบุไว้กันลืม):**
- **Step 2:** `analysis/sentiment.py` อ่าน `read_news()` → Ollama สรุป → การ์ด sentiment (ตอนนั้นเพิ่ม prefix `SENT-*`) — invariant honest (`sources:[url]` + disclaimer) + LLM ไม่แต่งตัวเลข engagement
- **Step 3:** SearXNG/RSS tier1 เพิ่ม + agent-browser tier2 fallback + engagement refine — เพิ่ม source fetcher ตามสัญญา NS-* เดิม (รับ session/คืน None เมื่อล่ม) ก็ครอบ degrade อัตโนมัติ
- **deferred owner-gate:** finBERT/transformers = dep ใหม่ → escalate owner ก่อน (P2_GATE §5)

---
---

# TEST_PLAN — AITrade Phase 2 · Step 2 (Sentiment card — read cache → LLM → honest card)

> **ผู้ออกแบบ:** Veda (QA) · mission `m-20260622-p2-veda-step2`
> **สัญญากลาง (source of truth) ->** `P2_GATE.md` §1 (single-owner), §3 (read contract), §4.4 (honest) · canonical design = `Design.md §6`
> **ขอบเขตรอบนี้ = Step 2 เท่านั้น:** `analysis/sentiment.py` (อ่าน `store.read_news(coin)` → Ollama local สรุป → การ์ด sentiment ต่อเหรียญ) + การ์ดบน dashboard. **ไม่แตะ Step 1 (scout/sources/store) และไม่แตะ Step 3 (SearXNG/agent-browser).**
>
> **นี่คือ test DESIGN ไม่ใช่ test code** — Dex แปลงเป็น `test_*.py` แบบ TDD (red->green) เอง. **Veda ไม่เขียน production code และไม่เขียนไฟล์ `test_*.py`** (design ผูกกับ contract ไม่ผูกกับ implementation)
> prefix ใหม่ ไม่ชนของเดิม: **SENT-** (sentiment.py), **SENT-DB-** (การ์ดบน dashboard), **SENT-INV-** (invariants Step 2)

## S2.0 หลักการ (ต่อจาก §0 / P2.0 — บังคับเหมือนเดิม)

- **read-only ฝั่ง analysis** — sentiment อ่านข่าวผ่าน `store.read_news(coin)` **อย่างเดียว**; **ห้าม import `news.sources`** และ **ห้ามยิง net เอง** (ตรวจ static/AST เลียน P2INV-1). net เดียวที่ยอมให้มี = call LLM ซึ่ง **inject ได้** (ไม่ยิงจริงตอน test)
- **inject LLM** — `summarize(coin, *, llm=<fake>)` (idiom เดียวกับ `narrate(client=...)` / `bitkub.fetch_ohlcv(session=...)`); `llm=None` → Ollama จริงผ่าน `analysis.llm`. **test ห้ามยิง Ollama จริง** — ป้อน fake llm ทุกเคส
- **เวลา = inject** — เคสที่แตะ stale/age ป้อน `now=` ตายตัว (read_news/meta จัดการ stale ภายในแล้ว — sentiment เห็นแค่ `[]`)
- **reuse ไม่สร้างใหม่** — `disclaimer` ใช้ `config.DISCLAIMER`, scrub คำการันตีใช้ `analysis.llm._scrub`/`_BANNED` เดิม (อย่าทำ banned-list ซ้ำ — ponytail). อ่าน cache reuse `store.read_news` (อย่าเขียน reader ใหม่)
- **honest เป็น contract** (§4.4) — การ์ดแนบ `sources:[url...]` + `disclaimer` เสมอ; LLM **พากย์ label+เหตุผล** เท่านั้น **ห้ามแต่ง/แก้ตัวเลข** engagement/จำนวนข่าว (เลียน INV-3/LLM-6: ตัวเลขมาจาก data ไม่ใช่ LLM)
- **soft-fail** — ข่าวว่าง / LLM ล่ม / LLM ตอบเพี้ยน → การ์ดยังคืนได้ ไม่ throw (เลียน LLM-4/LLM-5)

### S2.0.1 สัญญา (mini-contract ที่ design ยึด — ร่วมกับ Dex)

```python
# analysis/sentiment.py  (Step 2)
def summarize(coin, *, llm=None, now=None, cache_dir=None, model=DEFAULT_MODEL) -> dict:
    # 1) items = store.read_news(coin)            # read-only; [] = ไม่มีข่าว (รวม stale/หาย/พัง)
    # 2) items == []  → การ์ด state "no_news" (ไม่เรียก LLM, ไม่ error)
    # 3) มีข่าว → ส่ง snippet/engagement (data) ให้ LLM พากย์ → {label, reason}
    # 4) คืนการ์ด honest (sources+disclaimer; ตัวเลขจาก data)

card = {
  "coin": "BTC",
  "state": "ok" | "no_news",
  "label": "bullish" | "bearish" | "neutral",   # ★ valid set; no_news → "neutral" (หรือ None — ดู Risk S2-#1)
  "reason": str,            # คำพากย์ไทยจาก LLM (ผ่าน _scrub) — ไม่เชื่อตัวเลขจากตรงนี้
  "sources": [url, ...],    # url ของข่าวเหรียญนี้ (dedupe + cap + เรียง engagement_score) — ดู Risk S2-#3
  "n_items": int,           # นับจาก data (honest) — ไม่ใช่จาก LLM
  "disclaimer": DISCLAIMER, # reuse config.DISCLAIMER (INV-2 / §4.4)
  "ts": now,
}
```

---

## S2.1 analysis/sentiment.py — read cache → LLM narrate → honest card

| # | Input / สถานการณ์ | Expected behavior |
|---|---|---|
| SENT-1 ★ | **read-only invariant** — `summarize("BTC", llm=fake)` | อ่านข่าวผ่าน `store.read_news("BTC")` เท่านั้น (assert ถูกเรียกด้วย coin ตรง, ไม่ใช่ `read_news()` แล้วกรองเอง — Risk S2-#8); **ไม่เรียก `news.sources`**, ไม่ยิง net เอง |
| SENT-2 ★ | **inject LLM** — `llm=fake` คืน `{"label":"bullish","reason":"..."}` | ใช้ fake; **ไม่แตะ Ollama จริง**. assert ด้วย `llm` ที่ boom ถ้าถูกเรียกผิดเส้น (no_news path), และ fake ที่นับ call (มีข่าว → ถูกเรียก 1 ครั้ง) |
| SENT-3 ★ | **empty honest** — `read_news` คืน `[]` (mock store) | การ์ด `state=="no_news"`; **LLM ไม่ถูกเรียกเลย** (ป้อน `llm=boom` → ไม่ throw = พิสูจน์ short-circuit ก่อน LLM); ไม่ error; ยังมี `disclaimer` + `sources==[]` |
| SENT-4 ★ | **honest output** — มีข่าว 3 ชิ้น (fixture items มี url) | การ์ดมี `sources` = url ของข่าวเหรียญนี้ (ไม่ว่าง, ทุกตัวเป็น url จริงจาก items) + `disclaimer == config.DISCLAIMER` |
| SENT-5 ★ | **LLM ไม่แตะตัวเลข** — `llm` คืน reason ที่มีตัวเลข engagement มั่ว (เช่น "มี 9999 upvotes") | `n_items` / ตัวเลข engagement ในการ์ด = ค่าจาก `items` (data) **ไม่ใช่** จากข้อความ LLM; reason เก็บเป็น prose เฉย ๆ ไม่ถูก parse เป็นตัวเลข (เลียน INV-3/LLM-6) |
| SENT-6 ★ | **label valid set** — `llm` คืน `label` ปกติ | `card["label"] ∈ {"bullish","bearish","neutral"}` เสมอ |
| SENT-7 | **label เพี้ยน/นอกเซ็ต** — `llm` คืน `label="🚀moon"` / ว่าง / คีย์หาย | coerce → `"neutral"` (safe default, honest) ไม่ throw ไม่ปล่อย label เถื่อนออกการ์ด (เลียน LLM-4 validate — ดู Risk S2-#1) |
| SENT-8 | **LLM ล่ม** — `llm` โยน exception (timeout/down) | การ์ดยังคืน (ไม่ throw): `label="neutral"` + `reason` = fallback string (เลียน `narrate` `_FALLBACK`); ตัวเลข/sources/disclaimer ยังครบ (เลียน LLM-5) |
| SENT-9 | **LLM คืนว่าง/ช่องว่าง** — `llm` คืน `{"label":"bullish","reason":"   "}` หรือ `reason` หาย | `reason` → fallback (ไม่ปล่อย string ว่างออกการ์ด); label ยังใช้ได้ถ้า valid (เลียน LLM-4) |
| SENT-10 | **scrub การันตี** — `llm` คืน reason มีคำ `"การันตีกำไร"` | reason ในการ์ดถูก scrub (ไม่เหลือคำใน `_BANNED`) — reuse `analysis.llm._scrub` ไม่ทำ list ใหม่ (เลียน INV-2) |
| SENT-11 | **deterministic** — items เดิม + `llm` stub เดิม + `now` เดิม | เรียกซ้ำได้การ์ดเหมือนเดิมทุก field (ไม่มีสุ่ม/เวลา/net แทรก) |
| SENT-12 | **sources จาก items เหรียญนี้** — fixture by_coin คืนเฉพาะ BTC | `sources` = url ของ item BTC เท่านั้น (ไม่ปน url เหรียญอื่น); ทุก url ไม่ว่าง (ผูก P2INV-3 upstream) |
| SENT-13 | **dedupe + cap sources** — items มี url ซ้ำ + จำนวนมาก (เช่น 20 ชิ้น) | `sources` dedupe (ไม่มี url ซ้ำ) + cap ≤ N (เช่น 5–10) + เรียงตาม `engagement_score` มาก→น้อย (ดู Risk S2-#3) |
| SENT-14 | **โครงการ์ดครบ** — เคสมีข่าวปกติ | การ์ดมี key ครบ: `coin, state, label, reason, sources, n_items, disclaimer, ts` (ไม่ขาด field — กัน dashboard อ่านไม่เจอ) |

## S2.2 dashboard sentiment card — render (assert HTML + behavior)

> มิเรอร์ §8 (DB-*) แต่เป็นการ์ด sentiment. ขั้น render จริงตรวจด้วย `agent-browser` (snapshot) เสริม assert HTML ได้ตอน dashboard เดิน (เหมือน §10 หมายเหตุ) — **Step 3 future สำหรับ live data**

| # | Input | Expected (ตรวจ HTML ที่ render) |
|---|---|---|
| SENT-DB-1 | การ์ดมีผล `state=="ok"` | แสดง `label` (badge bullish/bearish/neutral) + `reason` (คำพากย์) ให้เห็น |
| SENT-DB-2 | การ์ด `state=="no_news"` | แสดง "ยังไม่มีข่าว" (honest) — **ไม่ใช่ error/หน้าพัง/การ์ดว่าง** (เลียน DB-8) |
| SENT-DB-3 | การ์ดมี `sources` | render เป็น **ลิงก์คลิกได้** (`<a href=url>`) ครบทุก url ใน sources (ผู้ใช้ตามไปอ่านข่าวจริงได้ — honest §4.4) |
| SENT-DB-4 | ทุกการ์ด sentiment | มี **disclaimer** "ไม่ใช่คำแนะนำการลงทุน" มองเห็นได้ (เลียน DB-7 / INV-2) |
| SENT-DB-5 | label = bullish/bearish/neutral | badge/สีสะท้อน label ตรง (assert class/data-attribute — ไม่ผูกโครง DOM ตายตัว เลียน §14 ปม assertion) |
| SENT-DB-6 | หน้าการ์ด sentiment ใด ๆ | **ไม่มี** string การันตี (`"การันตี"`/`"รับรองกำไร"`/`"ชัวร์"`) บนหน้า (เลียน INV-2 / DB-7) |
| SENT-DB-7 | การ์ดแสดงตัวเลข (ถ้ามี เช่น "อ้างอิง N ข่าว") | ตัวเลขที่โชว์ == `n_items`/engagement จาก data (ไม่ใช่จาก LLM prose) — เลียน DB-2 honest |

## S2.3 Invariant tests Step 2 (กฎเหล็ก — ผ่านทุก build ไม่ optional)

| # | Invariant | วิธีพิสูจน์ (behavior) |
|---|---|---|
| SENT-INV-1 ★ **single-owner ingest** | sentiment ไม่ scrape เอง | `analysis/sentiment.py` **ห้ามมี import `news.sources` / `requests`** (สแกน static/AST — เลียน P2INV-1); อ่านข่าวผ่าน `store.read_news` เท่านั้น |
| SENT-INV-2 ★ **no real net in tests** | ทุกเคส inject | monkeypatch `urllib`/`requests` ให้ boom + ป้อน `llm` fake → ชุด SENT ทั้งหมดยังเขียว (พิสูจน์ทุกเส้น inject จริง ไม่หลุดยิง Ollama/net — เลียน P2INV-6) |
| SENT-INV-3 ★ **no LLM-fabricated numbers** | ตัวเลขจาก data ไม่ใช่ LLM | ป้อน `llm` ที่คืน label/reason มีตัวเลขมั่ว → `n_items`/engagement ในการ์ดยังเท่าค่าจาก items (umbrella SENT-5; เลียน INV-3) |
| SENT-INV-4 **honest** | ทุกการ์ด = แนบ source+disclaimer, ไม่การันตี | ทุก state (ok/no_news) มี `disclaimer`; ไม่มีคำใน `_BANNED` ใน `reason`/หน้า (umbrella SENT-4/10, SENT-DB-4/6; เลียน INV-2) |
| SENT-INV-5 **read soft-fail透传** | sentiment ไม่ throw ทุกสภาพ cache | cache หาย/พัง/stale → `read_news` คืน `[]` → การ์ด no_news (ไม่ throw) — sentiment ไม่ต้องรู้จัก stale เอง (透传ผ่าน store; umbrella SENT-3, ผูก STORE-4/5/6/P2INV-5) |
| SENT-INV-6 **LLM prose-only** | LLM พากย์อย่างเดียว | LLM ล่ม/เพี้ยน/ว่าง → การ์ดยังคืนครบ ตัวเลข/sources ไม่หาย (umbrella SENT-7/8/9; เลียน LLM-4/5/6) |

---

## S2.4 สรุป coverage + ความเสี่ยงที่ต้องเตือน Dex

**Coverage map (ผูกกับ DoD ใน mission Step 2):**
- ★ read-only invariant (ไม่ import sources/net) → SENT-1, SENT-INV-1
- ★ inject llm ไม่ยิง Ollama จริง → SENT-2, SENT-INV-2
- ★ empty `[]` → no_news (ไม่เรียก LLM) → SENT-3, SENT-INV-5
- ★ การ์ดมี sources + disclaimer → SENT-4, SENT-12/13, SENT-DB-3/4, SENT-INV-4
- ★ LLM ไม่แตะตัวเลข engagement → SENT-5, SENT-INV-3, SENT-DB-7
- ★ label อยู่ในเซ็ต valid → SENT-6/7, SENT-DB-5
- soft-fail LLM ล่ม/เพี้ยน/ว่าง → SENT-7/8/9, SENT-INV-6 · scrub honest → SENT-10, SENT-DB-6 · deterministic → SENT-11

**⚠️ ความเสี่ยง/decision ที่อยากให้ Rey เคาะหรือ Dex ระวัง (จุดที่สัญญา Step 2 ยังกำกวม):**

1. **label มาจาก LLM = untrusted → ต้อง validate + นิยาม fallback** — mini-contract ให้ "LLM พากย์ label". label จึงเป็น output ที่ไม่น่าเชื่อ (parse พัง/นอกเซ็ตได้). **แนะนำ:** LLM คืน **JSON `{label, reason}`**, validate `label ∈ {bullish,bearish,neutral}`; parse พัง/นอกเซ็ต/ว่าง → **`"neutral"` + fallback reason** (เลียน LLM-4 validate). ขอ Dex ล็อก (ก) เซ็ต label ตายตัว (ข) ค่า fallback เป็น `"neutral"` (ค) no_news → label เป็น `"neutral"` หรือ `None`? (SENT-7 ออกแบบเป็น neutral — ขอยืนยัน)
2. **no_news ต้อง short-circuit ก่อน LLM** — ถ้าเรียก LLM แม้ items ว่าง = เปลือง + เสี่ยง LLM แต่งข่าวจากอากาศ (ไม่ honest). SENT-3 บังคับ "LLM ไม่ถูกเรียกเลย" ด้วย `llm=boom`. ขอ Dex ใส่ early-return เมื่อ `items==[]`
3. **sources dedupe + cap + order** — items อาจ url ซ้ำ/เยอะ. การ์ดโชว์ลิงก์ดิบทั้งหมด = รก + ซ้ำ. **แนะนำ:** dedupe url + cap ≤ N (เสนอ 5–10) + เรียงตาม `engagement_score` มาก→น้อย (โชว์ข่าวเด่นก่อน) — SENT-13 จับ regression. ขอ Dex เคาะค่า N
4. **ตัวเลขทั้งหมดต้องมาจาก data ไม่ใช่ LLM** — `n_items`/engagement/sources = derive จาก `items` เท่านั้น; LLM คืน **prose + label** เท่านั้น **ห้าม** ให้ LLM ป้อนตัวเลขเข้า field โครงสร้าง (SENT-5/INV-3). อย่า parse ตัวเลขจาก reason
5. **reuse ของเดิม อย่าทำซ้ำ (ponytail)** — `disclaimer` = `config.DISCLAIMER` (อย่า hardcode), scrub = `analysis.llm._scrub`/`_BANNED` (อย่าทำ banned-list ใหม่), อ่าน cache = `store.read_news` (อย่าเขียน reader/parse cache เอง). ถ้า sentiment เรียก `analysis.llm.narrate` ซ้ำได้ → scrub/fallback มาฟรี (พิจารณา reuse แทนเขียน LLM-call เส้นที่สอง)
6. **อ่านด้วย coin ตรง ไม่ใช่ read_news() แล้วกรองเอง** — ใช้ `read_news(coin)` (ผ่าน `by_coin` index, §3) ไม่ใช่ `read_news()` (ทั้งก้อน) แล้วมากรองใน sentiment — กันปน coin + ซ้ำงาน index (SENT-1/12)
7. **stale → no_news เงียบ vs โชว์ "ข่าวเก่า N นาที"** — ตามสัญญา §3 `read_news` stale → `[]` → การ์ด no_news (โปร่งใส แต่เงียบ). owner-facing อาจอยากให้การ์ดพูดว่า "อ้างอิงข่าวเก่า N นาที" ผ่าน `store.meta()` (ผูก Step1 Risk #3) แทนเหมารวมว่าไม่มีข่าว. **แนะนำ Step 2 คงสัญญาเดิม (no_news เงียบ ง่ายสุด)** แล้ว defer age-banner ไป Step 3 — **ขอ Rey เคาะ** ว่าเอาเงียบหรือโชว์ age
8. **scope การ์ด UI (กันทำเกิน)** — SENT-DB-* คุม *contract ที่ตรวจได้* (label/reason/sources-link/disclaimer/ไม่มีคำการันตี/no_news ไม่พัง). **รูปทรง/เลย์เอาต์/สี เป็นของ Sara+Dex** — assert แค่ "มี label + ลิงก์ source + disclaimer + no_news ไม่ error" พอ ไม่ผูก DOM ตายตัว (เลียน §14 ขอบเขต UI)

**Future (ไม่อยู่ใน gate Step 2 — ระบุไว้กันลืม):**
- **Step 3:** SearXNG/RSS + agent-browser tier2 + engagement refine + live-data render ตรวจด้วย agent-browser
- **age-banner:** ถ้า Rey เลือก "โชว์ข่าวเก่า N นาที" (Risk S2-#7) → เพิ่มเคส SENT ที่ใช้ `store.meta()` ตอนนั้น
- **deferred owner-gate:** finBERT/transformers = dep ใหม่ → escalate owner ก่อน (P2_GATE §5)
