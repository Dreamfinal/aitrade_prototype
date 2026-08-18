import requests
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"}
urls = [
    "https://fred.stlouisfed.org/release/dates?rid=10&mw=1&t=&od=2022-11-01",
    "https://fred.stlouisfed.org/release/10",
    "https://api.stlouisfed.org/fred/release/dates?release_id=10&file_type=json",
]
for u in urls:
    try:
        r = requests.get(u, headers=UA, timeout=30)
        print(r.status_code, len(r.text), u)
        low = r.text.lower()
        for kw in ("release date", "2024-", "consumer price"):
            j = low.find(kw)
            if j >= 0:
                print("   ...", " ".join(r.text[j-20:j+80].split())[:110])
                break
    except Exception as e:
        print("ERR", type(e).__name__, str(e)[:100], u)
