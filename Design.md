# AITrade — Design.md

> ## ⚠️ SUPERSEDED บางส่วน — PIVOT 2026-06-29
> เอกสารนี้เขียนยุค "crypto + local LLM (Ollama) อัตโนมัติ". ทิศปัจจุบันเปลี่ยนแล้ว → **canonical = STATUS.md + spec `docs/superpowers/specs/2026-06-29-smartmoney-gold-confluence-design.md`**
> สิ่งที่ **ยกเลิก** ในเอกสารนี้: **ส่วนที่ 5 ทั้งหมด** (LLM Ollama + ฮาร์ดแวร์ 2 เครื่อง federated + A/B 5 model), กฎ "ฟรีก่อน/local LLM พากย์", market = crypto/Bitkub (เปลี่ยนเป็นทอง XAUUSD/MT5)
> สิ่งที่ **ยังจริง**: data-spine-first, honest/disclaimer, ATR-based level/RR, action-first, indicator catalog (pandas-ta). **สมอง decision = Rex (Claude) ไม่ใช่ Ollama แล้ว**

> **AITrade** — ระบบ AI ช่วยวิเคราะห์ **crypto** (คู่ THB บน Bitkub) ของทีมเราเอง รันฟรีล้วนด้วย local LLM (Ollama)
> วิเคราะห์ + แนะนำ (decision-support) ผ่าน HTML dashboard — **ไม่กดซื้อขายให้อัตโนมัติ** (เจ้าของกดเองในแอป Bitkub)
> **canonical design (source of truth) -> ไฟล์นี้** | สถานะปัจจุบัน -> STATUS.md
> วิสัยทัศน์ + คำถามเปิดทั้งหมด เคาะโดยคุณ Top ผ่าน Rex แล้ว | เอกสารนี้เป็น input ให้ Rey แตกงานต่อให้ Dex
> **กลยุทธ์หลัก: ไม่ fork repo เดียว — เอา "ส่วนเก่งสุด" ของหลาย repo มาประกอบเป็นตัวเรา + ทำให้ฟรี**

---

## ส่วนที่ 1 เป้าหมาย + ขอบเขต

### เป้าหมาย (goals)
1. **dashboard วิเคราะห์ crypto** — เปิดดูการ์ดแต่ละเหรียญ มีปุ่มสั่งวิเคราะห์ (ทีละเหรียญ / ทั้งกระดาน) + โชว์ "วิเคราะห์ล่าสุด N นาทีที่แล้ว"
2. **บอกราคาซื้อ-ขายเป็นบาท** — ทุกการวิเคราะห์ต้องให้ **entry (ซื้อที่) / target (ขายทำกำไร) / stop-loss (ตัดขาดทุน)** เป็นบาท + risk:reward เพื่อเอาไปตั้งใน Bitkub ได้เลย
3. **TA Advisor** — แนะว่ากราฟสถานการณ์แบบนี้ควรใช้เทคนิคไหน **เรียงลำดับ 1-2-3-4-5 + x (ห้ามใช้)**
4. **ฟรีล้วน** — ไม่มีจุดไหนบังคับจ่ายเงิน (LLM = Ollama local, data = Bitkub public API, TA = pandas-ta-classic, runtime = เครื่องทีม)
5. **A/B model test** — เลือก model ที่ใช้วิเคราะห์ได้ตอนกดปุ่ม เพื่อเทียบผลแต่ละตัว
6. **action-first + honest (สไตล์ทีม)** — ชู "ต้องทำอะไร" เป็นพระเอก, ทุกอย่างเป็น "แนะนำ ไม่การันตี" + แถบความเชื่อมั่น + โชว์ที่มา

### ขอบเขต MVP (in-scope Phase 1)
- watchlist crypto แบบ config (เหรียญที่มีคู่ THB จริงบน Bitkub — ดูส่วนที่ 9 verify)
- ดึงราคา Bitkub (คู่ THB) + indicator + วิเคราะห์ด้วย Ollama -> verdict + score + entry/target/stop-loss (฿) + RR
- HTML dashboard + ปุ่มวิเคราะห์ (ทีละ/ทั้งกระดาน) + A/B model selector + market selector (crypto=on) + ปุ่ม "อัตโนมือ" (มุข, disabled)
- รันบนเครื่องทีม (GPU) — ผ่าน FastAPI local

### Non-goals (ตัดออกชัดเจน — กัน scope creep)
- **ไม่ใช่ระบบเทรดอัตโนมัติใน MVP** — ไม่ส่งคำสั่งซื้อขายจริง (auto-trade = Phase 5 opt-in, human-in-the-loop, ไม่ full-auto)
- Phase 1 **ไม่มี** news/sentiment (Phase 2), ไม่มี deep-dive 3-agent (Phase 3), ไม่มี push เข้าแชต (Phase 4)
- ไม่ทำ backtest engine เต็มรูป (จูน threshold ของ TA ทำเท่าที่จำเป็น)
- ไม่ fine-tune โมเดลเอง (ใช้ Ollama ที่มี)
- ไม่ใช่ที่ปรึกษาการเงินตามกฎหมาย

---

## ส่วนที่ 2 สถาปัตยกรรมภาพรวม + ที่มาของแต่ละส่วน

```
   [config watchlist]
          |
          v
  +----------------+   +------------------------+   +-------------------+
  |   DATA LAYER   |   |     ANALYSIS LAYER     |   |   OUTPUT LAYER    |
  | data_provider  |-->| indicators (pandas-ta) |-->|  cache (JSON+ts)  |
  | Bitkub (CCXT)  |   | TA Advisor             |   |  FastAPI server   |
  | rate-limit     |   | Ollama (LiteLLM)       |   |  HTML dashboard   |
  | resilience     |   | [P3: 3-agent CoT]      |   |  [P4: notify]     |
  +----------------+   +------------------------+   +-------------------+
          ^                                                  |
          |                                                  v
   Binance/CoinGecko (fallback)                    [P2: news scout] -> cache
```

โหมดทำงาน: dashboard อ่านจาก **cache** (เร็ว ไม่รอ LLM) · กดปุ่ม -> server รัน analysis job เบื้องหลัง -> อัปเดต cache + reset timer "ล่าสุด N นาที"

### ส่วนไหนลอก/อิงจากที่ไหน (multi-repo fusion + ทำฟรี)

| ส่วนของ AITrade | ลอก/อิงจาก | License | เอาอะไรมา (ลอกหลักการ ไม่ก๊อปดิบ) |
|---|---|---|---|
| **โครงสถาปัตยกรรม + data abstraction + notifier** | daily_stock_analysis (ZhuLinsen) | MIT | data_provider/ แยก source ออกจาก logic; LLM ผ่าน LiteLLM สลับ Ollama<->cloud ด้วย env; rate-limit/skip/cache pattern; bot/platforms/ (discord/telegram) |
| **สมองวิเคราะห์เชิงลึก (P3)** | FinRobot / finrobot_equity (AI4Finance) | Apache-2.0 | 3-agent CoT: Data -> Concept -> Thesis (บน AutoGen); เสียบ Ollama ผ่าน OAI_CONFIG_LIST |
| **signal เด็ด (insider/on-chain)** | LLM-Stock-Analyzer | (ตรวจ license ก่อนหยิบโค้ด) | scrape insider + prompt แยก short/long timeframe |
| **news/sentiment scout (P2)** | last30days-skill (mvanhorn) — **เอาหลักการ ไม่ใช่โค้ด** | (paid, ไม่ลอกโค้ด) | engagement scoring + 30-day window + cap 3/author; ทำฟรีด้วย Reddit `.json` + HN API + SearXNG (ตัด X) |
| **news scout fallback scrape (P2)** | agent-browser (vercel-labs) | Apache-2.0 (ติดตั้งแล้ว v0.29.1) | คุมเบราว์เซอร์จริงดึงเว็บ JS หนัก/ไม่มี API — เป็น fallback ชั้น 2 เท่านั้น |
| **TA Advisor (P1 indicator / P3 full)** | ห้องสมุดทีม `learning/ta-*` + pandas-ta-classic | (lib ฟรี BSD/MIT) | indicator/candlestick/chart pattern คำนวณเอง; ตาราง situation->technique |
| **output style + disclaimer** | ทีมเราเอง | — | action-first dashboard + "ไม่ใช่คำแนะนำการลงทุน" |

> **ฟรีพิสูจน์แล้ว:** ตัวจ่ายเงินมีแค่ "API 3 ท่อ" (LLM cloud / data premium / news premium) — AITrade เลี่ยงครบด้วย Ollama + Bitkub + pandas-ta-classic + Reddit/HN/SearXNG

---

## ส่วนที่ 3 TA Advisor (หัวใจของระบบ)

**โครง:** `Bitkub OHLCV -> indicators -> situation classifier -> technique ranker -> level calculator -> Ollama พากย์ไทย -> dashboard`

- **classifier = rule-based ไม่ใช่ LLM** (deterministic + ฟรี + ไม่กิน token) — จำแนก 6 สภาพกราฟจาก ADX/Bollinger/volume
- **Ollama ทำหน้าที่ "พากย์" เท่านั้น** — รับ structured input (สภาพ + อันดับเทคนิค + ตัวเลข) แล้วเรียบเรียงเป็นไทยอ่านง่าย + เหตุผล -> ตัวเลขมาจากสูตรเสมอ ไม่ให้ LLM แต่ง

### Situation -> technique ranking (เรียง 1-2-3-4-5 + x ห้ามใช้)

| สภาพกราฟ (เกณฑ์) | 1 | 2 | 3 | 4 | 5 | x ห้ามใช้ |
|---|---|---|---|---|---|---|
| **Trending up** (ADX>25, ราคา>EMA) | EMA/SMA cross | MACD | ADX | OBV/volume | Engulfing ตามเทรนด์ | RSI overbought, mean-reversion |
| **Trending down** (ADX>25, ราคา<EMA) | EMA/SMA cross | MACD | ADX | Shooting Star | volume | RSI oversold (อย่ารีบช้อน) |
| **Ranging** (ADX<20) | support/resistance | RSI | Bollinger | Stochastic | Doji ขอบกรอบ | MACD cross, ไล่ breakout |
| **Volatile** (ATR สูง) | ATR (คุมไซส์/SL) | Bollinger width | volume | S/R | — | สัญญาณเดี่ยวทุกตัว |
| **Breakout** (ทะลุ S/R + volume พุ่ง) | volume confirm | breakout level | ATR (SL) | MACD | OBV | RSI overbought, mean-reversion |
| **Low-volume/unclear** | **"รอ" (no-trade)** | S/R | volume watch | — | — | ทุก entry signal |

### entry / target / stop-loss (ATR-based, ฟรี)
- **Entry** = ราคาปัจจุบัน หรือจุดย่อแตะ EMA20/support (ตามสภาพ)
- **Stop-loss** = entry - (k x ATR), k ~1.5-2 (ปรับตามผันผวนจริง ไม่ใช่ % ตายตัว)
- **Target** = entry + (R x ระยะ SL), R >= 2 (risk:reward 1:2) หรือ resistance ถัดไป
- แสดง **RR ratio** ทุกครั้ง

### indicator catalog (pandas-ta-classic — ฟรี)
- **P1:** RSI(14), SMA20/50, MACD, volume, **+ EMA20, Bollinger, ATR(14), ADX(14)** (ATR+ADX จำเป็นต่อ classifier + SL)
- **P3:** + Stochastic, OBV, candlestick patterns (Engulfing/Hammer/Doji/Star), chart patterns (S/R, breakout, double top/bottom)

---

## ส่วนที่ 4 สแต็กเทคนิค + ตารางฟรี/เสี่ยงเสียเงิน

| ชั้น | ตัวเลือก (free-first) | ฟรี? | จุดเสี่ยงเสียเงิน (ต้องเลี่ยง) |
|---|---|---|---|
| LLM | Ollama local ผ่าน LiteLLM | ใช่ | cloud (Claude/GPT) = opt-in ผ่าน env เท่านั้น, default ต้อง Ollama |
| TA คำนวณ | pandas-ta-classic (ลงง่าย ไม่ต้อง TA-Lib) | ใช่ | TA-Lib ฟรีแต่ติดตั้งยาก = optional ภายหลัง |
| price data | Bitkub public API (คู่ THB, ไม่ต้อง key) | ใช่ | endpoint trading/account ต้อง key = ไม่แตะใน MVP |
| price fallback | Binance/CoinGecko ผ่าน CCXT | ใช่ | — |
| news/sentiment (P2) | Reddit `.json` + HN API + SearXNG + finBERT | ใช่ | SerpAPI/Tavily/ScrapeCreators/Perplexity = เลี่ยง; X (Twitter) ไม่ฟรี = ตัดทิ้ง |
| orchestration (P3) | AutoGen ชี้ Ollama (OAI_CONFIG_LIST) | ใช่ | ค่าเริ่มต้น AutoGen เล็ง OpenAI -> override ทุกที่ |
| runtime | เครื่องทีม (GPU) ผ่าน FastAPI + Task Scheduler | ใช่ | GitHub Actions ไม่มี GPU รัน Ollama ไม่คุ้ม -> ไม่ใช้ |
| notify (P4) | Discord webhook / Telegram bot | ใช่ | เลือกช่องฟรี |
| dashboard | HTML + FastAPI local | ใช่ | — |

### Rate-limit resilience (Bitkub public = 100 req/วินาที, เกิน -> 429 บล็อก 30 วิ)
ใช้งานจริงของเรา (ไม่กี่เหรียญ × ไม่กี่รอบ/วัน + cache) = หลักสิบ req/วัน ห่างเพดานมาก แต่กันไว้ 4 ชั้น:
1. **Cache + TTL** — dashboard อ่าน cache, ยิง API เฉพาะตอนกด/ข้อมูลเก่าเกิน TTL
2. **Rate limiter (token bucket)** — หรี่เพดานตัวเองที่ ~5-10 req/วิ + เว้นจังหวะ
3. **Backoff + retry** — เจอ 429 -> รอ 30 วิ -> retry (exponential)
4. **Multi-provider fallback** — Bitkub ล่ม -> สลับ Binance/CoinGecko ผ่าน CCXT อัตโนมัติ
> หมายเหตุ: limit เป็น per user/IP -> 2 เครื่องอยู่ LAN เดียว ช่วยหนีลิมิตไม่ได้; ที่ช่วยจริงคือ cache + fallback

---

## ส่วนที่ 5 LLM + ฮาร์ดแวร์ 2 เครื่อง (federated)

**2 เครื่อง VRAM 8GB เท่ากัน** -> กลยุทธ์ = **federated แบ่ง request คนละเครื่อง (scale-out) ไม่ split โมเดล** (Wi-Fi รับ split ไม่ไหว) — ลอกแพทเทิร์น MiroFish (asyncio.gather ยิง 2 endpoint)

| เครื่อง | สเปก | บทบาท |
|---|---|---|
| **Laptop** | RTX 5060 8GB (GDDR7 ~448GB/s, เร็วกว่า) | สายวิเคราะห์เหรียญ (reasoning หนัก) |
| **PC** (`OLLAMA_PC` environment variable) | RTX 4060 8GB | สายหาข่าว (เบา รันถี่ขนาน) |

### Model (พร้อมครบในเครื่องแล้ว — A/B selector มี 5 ตัว)
| งาน | model | machine | หมายเหตุ |
|---|---|---|---|
| วิเคราะห์หลัก | `qwen2.5:7b` | laptop | tool-call/JSON เสถียรสุด |
| วิเคราะห์/deep-dive | `qwen3:8b` | laptop | reasoning แรงขึ้น (ปิด thinking เวลาทำ JSON) |
| A/B นอกค่าย Qwen | `llama3.1:8b` | laptop | tool-call ดี |
| news + เกลาไทย | `scb10x/typhoon2.5-qwen3-4b` | PC | เบา + ไทยคม |
| ไทยลึก | `scb10x/typhoon2.1-gemma3-12b` | laptop/PC | (ไม่มี typhoon2.5-qwen3-12b บน Ollama) |
| embedding | `nomic-embed-text` | PC | RAG/ข่าว |

> A/B selector ที่ปุ่มวิเคราะห์ route ไปเครื่องที่โฮสต์ model ตัวนั้น (model->endpoint map ใน config)
> กฎ model: **Qwen family = tool-calling เสถียรสุด** · เลี่ยง Gemma/DeepSeek-R1/MoE (tool-call อ่อน, JSON เพี้ยน) · ภาษาไทย = "Qwen คิดอังกฤษ -> Typhoon เกลาไทย" (ตรงกฎทีม)
> ข้อจำกัด: VRAM 8GB ตึง -> ใช้ Q4 + ปิด thinking + ยึด 4-7B · Ollama เปิด `0.0.0.0` ไม่มี auth -> บีบ firewall เฉพาะ IP laptop + อัปเดตปิด CVE

### แบ่งงาน 2 เครื่องต่อเฟส
| เฟส | Laptop (5060) | PC (4060) |
|---|---|---|
| P1 dashboard | qwen2.5:7b วิเคราะห์+verdict | ขนานวิเคราะห์หลายเหรียญ / สำรอง |
| P2 news | วิเคราะห์เหรียญต่อ | typhoon-4b สรุปข่าว+engagement ขนาน |
| P3 deep-dive | 2-3 agent reasoning (qwen2.5/qwen3) | agent ที่ 3 / news-feed agent แยกเครื่อง |

---

## ส่วนที่ 6 แผนเป็นเฟส (ตัวเล็กที่ทำงานได้ก่อน)

### Phase 0 — Spike พิสูจน์ท่อ (เล็กสุด กันเสียเวลาเปล่า)
- (ก) script เดียว: Bitkub ดึง BTC -> indicator -> Ollama สรุป -> print
- (ข) micro-spike: ยิง Reddit `.json` 1 subreddit ดู rate/format ใช้ได้จริง
- (ค) **verify §9** (CCXT bitkub OHLCV / คู่ THB / history พอ)
- **DoD:** เห็นบทวิเคราะห์ BTC ออกจอ บนเครื่อง GPU ทีม ฟรี

### Phase 1 — MVP Prototype (พระเอก = prototype แรกที่คุณ Top จะได้ดู)
- data_provider บาง: Bitkub fetcher (CCXT หรือ REST, คู่ THB) + rate-limit resilience 4 ชั้น
- indicators เต็ม (RSI/SMA/MACD/vol + ATR/ADX/Bollinger/EMA) ด้วย pandas-ta-classic
- analysis -> Ollama -> **verdict + score + entry/target/stop-loss (฿) + RR**
- FastAPI: `GET /report`, `POST /analyze/{coin}`, `POST /analyze-all` + job state (running/done)
- HTML dashboard (A001 style): การ์ดเหรียญ + "ล่าสุด N นาที" + ปุ่มวิเคราะห์ (ทีละ/ทั้งกระดาน) + **A/B model selector (5 ตัว)** + market selector (crypto=on, อื่น=coming soon) + ปุ่ม **"อัตโนมือ"** (disabled, มุข)
- รันบนเครื่องทีม
- **DoD:** เปิด dashboard กดปุ่มแล้ววิเคราะห์ crypto ได้จริง เห็นราคาซื้อ/ขาย/ตัดขาดทุน ฟรี 100%

### Phase 2 — News/Sentiment Scout
- sub-agent ดึงข่าว/โพสต์: ชั้น1 Reddit `.json` + HN API + SearXNG/RSS -> ชั้น2 agent-browser fallback
- engagement scoring (30 วัน, cap 3/author) -> cache กลาง (เก็บ url ทุกข่าว)
- analysis engine อ่าน cache -> Ollama สรุป sentiment + แนบที่มา -> การ์ด sentiment บน dashboard
- finBERT (ฟรี) เสริม sentiment ได้
- **gate ก่อนเริ่ม:** Rey นิยาม "news-scout เป็นเจ้าของชั้น ingest แหล่งเดียว -> เขียน cache กลาง -> ตัวอื่นอ่าน ไม่ scrape ซ้ำ"

### Phase 3 — Deep-dive + TA Advisor เต็มรูป
- 3-agent CoT (FinRobot/AutoGen + Ollama): Data -> Concept -> Thesis (กิน news cache จาก P2)
- **TA Advisor เต็ม:** situation classifier (6 สภาพ) + technique ranker (ตาราง 1-5-x) + candlestick/chart pattern
- gate: ผ่านก็ต่อเมื่อ local model ทำ multi-agent loop ไม่พังบ่อย (ไม่งั้นแทรก LiteLLM proxy / ลด agent)

### Phase 4 — Signals + Push + Schedule
- entry/target/SL เป็น actionable signal + sentiment/TA shift -> trigger
- push Discord/Telegram + cron ประจำวันบนเครื่องทีม

### Phase 5 — Auto-trade (opt-in, ท้ายสุด — ยังไม่อิมพลีเมนต์)
- wire ปุ่ม "อัตโนมือ" ให้ทำงานจริง + **human-in-the-loop ยืนยันก่อนกดทุกครั้ง** (ห้าม full-auto)
- API key (secret) เข้ารหัส แยก ไม่ลง git
- เปิดได้เมื่อ local LLM พิสูจน์ reasoning แม่นพอ (ผ่าน A/B test จาก P1)
- **execution = per-market adapter** (ตาม market selector): crypto → Bitkub API · forex/ทอง → MT5 (`MetaTrader5` Python). pipeline วิเคราะห์ใช้ร่วม (market-agnostic) แต่ **order path แยกต่อ market** — เพิ่ม market ใหม่ = เพิ่ม adapter ตัวเดียว ไม่แตะ analysis
- ⚠️ legal/regulatory เช็คต่อ market ก่อนเปิดเงินจริง (forex offshore broker = gate เพิ่มจาก crypto)
- 🆕 **สเปกลงมือเต็ม → `MT5_PIVOT_SPEC.md`** (ส่วนที่ 11 สรุป)

> หลักทีม: **data spine สดก่อน feature เสมอ** | ฟรีก่อน | ตัวเล็กที่รันได้ก่อน | อย่า over-engineer

---

## ส่วนที่ 7 ความเสี่ยง + ข้อควรระวัง

1. **License attribution** — daily_stock_analysis = MIT, FinRobot = Apache-2.0 (NOTICE+TRADEMARK), agent-browser = Apache-2.0. เก็บ copyright notice + attribution. **LLM-Stock-Analyzer + last30days = เช็ค license ก่อน; ถ้าไม่ชัดลอกแค่แนวคิดแล้วเขียนใหม่** (last30days ไม่ลอกโค้ดอยู่แล้ว)
2. **TA ไม่แม่น 100%** — งานวิจัย (Park & Irwin) ชี้ได้ผลบางสูตร/บางตลาด/บางช่วง -> ทุก output = "แนะนำ + แถบความเชื่อมั่น" ห้าม "การันตี"
3. **Data-snooping / overfitting** — จูน threshold (ADX 25, k=2) จนสวยกับอดีต = พังกับอนาคต -> backtest แยก train/test, อย่าจูนจนเป๊ะ, re-evaluate เป็นระยะ
4. **Crypto ผันผวนสูง** — pump/dump, ข่าวเดียวเด้ง 20% -> ATR-based SL + position sizing, ห้าม % ตายตัว; sentiment crypto เต็ม shill -> เป็น context ประกอบ ห้ามเป็น buy/sell ตรง ๆ
5. **LLM hallucination** — ตัวเลขสำคัญดึงจาก data/สูตร ไม่ให้ LLM แต่ง; ทุก output trace กลับ data ดิบ + โชว์ที่มา
6. **คุณภาพ local model** — reasoning อ่อนกว่า cloud + tool-calling อาจล้มใน multi-agent -> ยึด Qwen dense + validate JSON + retry + LiteLLM proxy ถ้าจำเป็น; P1 ใช้ single-call เลี่ยงปัญหานี้
7. **scrape fragility (P2)** — Reddit/SearXNG/agent-browser ล่ม/เปลี่ยน HTML -> fail-loud + cache + degrade (ขาด signal ไม่ล้มทั้ง run); Reddit `.json` 10 req/min -> throttle
8. **Disclaimer บังคับ** — ทุก output: "ข้อมูลนี้สร้างโดย AI เพื่อการศึกษาเท่านั้น ไม่ใช่คำแนะนำการลงทุน"
9. **Auto-trade (P5) = เงินจริง** — human-in-the-loop เสมอ, API key ระวังหลุด, บอทพลาด = ขาดทุนจริง

---

## ส่วนที่ 8 โครงโฟลเดอร์ที่เสนอ (Phase 1, บาง)

```
AITrade/
  Design.md          <- ไฟล์นี้ (canonical)
  STATUS.md          <- สถานะ
  config/
    watchlist.yml    <- รายการเหรียญ (คู่ THB ที่ verify แล้ว)
    .env.example     <- LLM endpoints (2 เครื่อง), model->endpoint map, TTL
  data_provider/
    base.py          <- interface (แนวจาก daily_stock_analysis)
    bitkub.py        <- CCXT/REST Bitkub fetcher + rate-limit resilience
  analysis/
    indicators.py    <- pandas-ta-classic (RSI/SMA/MACD/ATR/ADX/Bollinger/EMA)
    ta_advisor.py    <- (P1: indicator+entry/target/SL) (P3: classifier+ranker)
    llm.py           <- LiteLLM wrapper (Ollama, multi-endpoint, model selectable)
    analyze.py       <- วิเคราะห์ 1 เหรียญ -> structured result
  output/
    cache.py         <- JSON cache + timestamp
    dashboard.py     <- HTML (การ์ด + ปุ่ม + A/B selector + อัตโนมือ)
  server.py          <- FastAPI: /report /analyze/{coin} /analyze-all
  # P2: news/ (scout + engagement scoring + agent-browser fallback)
  # P3: deepdive/ (AutoGen 3-agent CoT, OAI_CONFIG_LIST)
  # P4: notify/   # P5: autotrade/ (human-in-the-loop)
```

---

## ส่วนที่ 9 verify ก่อนเริ่ม (P0 spike ต้องเช็ค — จากรีวิว /writing-plans)

1. **CCXT bitkub มี fetchOHLCV ไหม** — ถ้าไม่ ใช้ Bitkub REST `/tradingview/history` (resolution 1/5/15/60/240/1D) ตรง
2. **เหรียญไหนมีคู่ THB จริงบน Bitkub** — BTC/ETH/SOL/XRP/ADA/DOGE น่าจะมี; BNB/AVAX ต้องเช็ก (อาจไม่มีคู่ THB) -> ปรับ watchlist ตามจริง
3. **ปริมาณแท่งเทียนพอคำนวณ indicator** (SMA50/ADX14 ต้องการ history พอ)
```

---

## ส่วนที่ 10 — P7 Chart Visualization (เห็นภาพกราฟ + ทาบการวิเคราะห์)

> สถานะ: **draft รอ owner เคาะ** (เพิ่ม 2026-06-25) · phase numbering ตาม STATUS (P6 = auto-trade, chart = P7 ถัดไป)
> **ที่มา:** roadmap แรก (P0–P6) เน้น "ตัวเลขแม่น + คำแนะนำถูก + เกราะ auto-trade" ตามกฎ *data spine สดก่อน feature*. แกนนิ่งแล้ว → ชั้น visualize ทำให้คน "เข้าใจทันทีว่าทำไมระบบแนะนำแบบนี้" = ผลตอบแทนสูง คุ้มทำตอนนี้

### เป้าหมาย
ยกระดับ TA Advisor จาก **"ข้อความล้วน"** → **"เห็นกราฟแท่งเทียนจริง + ทาบสิ่งที่วิเคราะห์ลงบนกราฟ"** — entry/target/SL, indicator ที่ classifier ใช้, ป้ายสภาพ+เทคนิค โผล่บนภาพเดียว อ่านปุ๊บเข้าใจปั๊บ

### สแต็ก (ฟรีล้วน — ตรงกฎเหล็ก #1)
- **lightweight-charts** (TradingView, Apache-2.0, ~35KB, ไม่มี dep) — candlestick มาตรฐานวงการ, วาง marker/line overlay ได้ native, render ฝั่ง client
- **data = OHLCV ที่ data_provider ดึงมาอยู่แล้ว** — server ส่ง OHLCV array เพิ่มใน JSON ที่มีอยู่ (ไม่ยิง API เพิ่ม, ไม่เพิ่ม load, ฟรี) · ดึง ~100–200 แท่งพอโชว์
- render = JS ใน dashboard, **lazy** ตอนกดเปิดเหรียญ (ไม่ block /report load — cache อ่านเร็วเหมือนเดิม)

### ขอบเขต MVP (P7.1 — ทำก่อน)
- candlestick chart ต่อเหรียญ (กดการ์ด → ขยาย/inline กราฟ)
- **overlay 3 เส้น level:** entry (เขียว) / target (น้ำเงิน) / stop-loss (แดง) — ทาบเลขที่ระบบคำนวณอยู่แล้ว เอาไปตั้งใน Bitkub ได้เลย
- **overlay indicator ที่ classifier ใช้:** EMA20 + Bollinger band → เห็นว่าทำไม classify เป็นสภาพนั้น
- **ป้ายมุมกราฟ:** สภาพกราฟ (เช่น "Trending up") + technique อันดับ 1-2-3 → เชื่อม TA Advisor เข้ากับภาพ

### ขอบเขตขยาย (P7.2 — optional, ทำเมื่อ MVP พิสูจน์คุ้ม)
- marker จุด candlestick pattern ที่ตรวจเจอ (Engulfing/Hammer/Doji) วางตรงแท่งจริง
- เส้น S/R + breakout zone ทาบกราฟ
- timeframe selector (15/60/240/1D) — ใช้ resolution Bitkub REST ที่รองรับอยู่แล้ว

### ไม่ทำ (กัน scope creep)
- ❌ interactive charting วาดเส้นเองได้ (= TradingView เต็ม, YAGNI)
- ❌ real-time streaming tick (อัปเดตตอนกดวิเคราะห์/refresh พอ — ตรงโหมด cache เดิม)
- ❌ เก็บ historical OHLCV ยาวเป็น DB (ดึงสด/cache สั้นพอ)

### DoD
เปิด `/report` → กดเหรียญ → เห็นกราฟแท่งเทียน + เส้น entry/target/SL ทาบ + ป้ายสภาพ+เทคนิค → **เข้าใจคำแนะนำจากภาพได้โดยไม่ต้องอ่านข้อความยาว**

### ความเสี่ยง/ระวัง
- OHLCV history ต้องพอ (Bitkub REST `/tradingview/history`) — ~100–200 แท่ง ไม่ต้องมาก
- กราฟต้องไม่ block dashboard load → lazy render เฉพาะตอนกดเปิด

---

## ส่วนที่ 11 — MT5 Multi-Market Pivot (เคาะ 2026-06-26)

> สเปกลงมือเต็ม + ลำดับงาน → **`MT5_PIVOT_SPEC.md`** (ไฟล์นี้สรุปการตัดสินใจ) · research → `[[mt5-quant-trading-for-aitrade]]`

**ทิศ:** บอส owner สั่ง "ยึด MT5" = เปลี่ยน asset class (forex/ทอง/ดัชนี) ไม่ใช่ rebuild — pipeline วิเคราะห์ market-agnostic อยู่แล้ว เติม MT5 เป็น data/execution adapter

**การตัดสินใจที่ล็อก (คุณTop):**
1. **โบรก = Exness** (MT5 + Python API, demo ฟรี) — เริ่ม demo+เงินเล็ก, ลูกค้าไทย offshore (ก.ล.ต.ไทยไม่คุม) → เทสถอนรอบเล็กก่อน
2. **สถาปัตยกรรม A** — MT5 = ท่อ data+order, AITrade คุมต่อ (reuse สูงสุด, terminal เปิดค้าง ไม่ 24/7, Windows-only)
3. **quant ถูกวิธี** — Ollama เสนอ hypothesis → MT5 Optimizer → MT5 forward-test (OOS) → Ollama วิจารณ์ (กัน overfitting)
4. **market env layer 6 ปัจจัย** — regime(200MA)/session/cost(swap)/ATR/news/correlation
5. **rebalance ตามความเสี่ยง** — volatility targeting / risk parity
6. **quant components** — 🟢 Monte Carlo/Walk-forward/Vol-target/**Deflated Sharpe ≥0.95** · 🟡 Pairs trading (optional) · 🔴 เลี่ยง Kelly เต็ม/ML feature-hunt
7-9. **principle** — แมท=เกราะกันเจ๊ง ไม่เสก edge · Simons "รวมสัญญาณอ่อนหลายตัว อย่าหา holy-grail เดี่ยว" · MIT OCW 18.S096 เรียนฟรี

**กฎกันพลาดเบอร์ 1:** ทุก threshold = starting point มีเหตุผล ไม่ใช่จูนแล้ว → ต้องผ่าน walk-forward/OOS ก่อนเชื่อ

**ลำดับงาน (ให้ Rey แตก Dex):** T1 spike (`fetch_ohlcv` Exness demo + verify tz/symbol) → T2 provider+registry → T3 account/portfolio → T4 env layer → T5 quant harness → T6 order path (paused รอ owner)
