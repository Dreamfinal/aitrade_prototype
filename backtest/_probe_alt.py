import os, json, requests
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"}
print("ENV keys:", [k for k in os.environ if any(x in k.upper() for x in ("FRED","BLS","QUANDL","NASDAQ","FMP"))])

# BLS public API v2 (no key, 25 req/day) — returns CPI data; test reachability + does it carry any date meta
try:
    r = requests.post("https://api.bls.gov/publicAPI/v2/timeseries/data/",
                      json={"seriesid": ["CUSR0000SA0"], "startyear": "2025", "endyear": "2025"},
                      headers=UA, timeout=30)
    print("BLS API status", r.status_code, "len", len(r.text))
    if r.ok:
        j = r.json(); print("  keys:", list(j.keys()), j.get("status"))
except Exception as e:
    print("BLS API ERR", type(e).__name__, str(e)[:80])

# FRED API without key (confirm it only needs a key, endpoint reachable)
try:
    r = requests.get("https://api.stlouisfed.org/fred/release/dates?release_id=10&file_type=json",
                     headers=UA, timeout=30)
    print("FRED API status", r.status_code, "body", r.text[:150])
except Exception as e:
    print("FRED API ERR", type(e).__name__, str(e)[:80])
