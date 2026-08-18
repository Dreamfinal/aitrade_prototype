"""Probe free CPI release-date sources; compare to red_news.csv CPI rows in range."""
import re
import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}


def try_url(u, timeout=60):
    try:
        r = requests.get(u, headers=UA, timeout=timeout)
        return r.status_code, r.text
    except Exception as e:
        return None, f"{type(e).__name__}: {str(e)[:120]}"


SRC = [
    "https://fred.stlouisfed.org/release/dates?rid=10&limit=250",
    "https://www.bls.gov/schedule/news_release/cpi.htm",
    "https://www.bls.gov/schedule/archives/cpi_nr.htm",
]
for u in SRC:
    sc, txt = try_url(u)
    if sc is None:
        print(f"[FAIL] {u}\n   {txt}")
        continue
    ds = sorted(set(re.findall(r"\b(20[12]\d-\d\d-\d\d)\b", txt)))
    print(f"[{sc}] len={len(txt)} isodates={len(ds)}  {u}")
    if ds:
        print("   iso sample:", ds[:3], "...", ds[-3:])
    # BLS pages use "Month DD, YYYY"
    md = re.findall(r"([A-Z][a-z]+ \d{1,2}, 20[12]\d)", txt)
    if md:
        print("   textdates:", len(md), md[:3], "...", md[-3:])
