import requests, time
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml"}
S = requests.Session(); S.headers.update(UA)
tries = [
    "https://fred.stlouisfed.org/release/dates?rid=10&mw=1000",
    "https://fred.stlouisfed.org/release?rid=10",
]
for u in tries:
    for attempt in range(3):
        try:
            r = S.get(u, timeout=60)
            t = r.text
            print(r.status_code, len(t), u)
            if r.status_code == 200:
                import re
                dates = re.findall(r"20(?:2[2-6])-\d{2}-\d{2}", t)
                print("   dates found:", len(dates), "sample:", sorted(set(dates))[:6], "..", sorted(set(dates))[-4:])
            break
        except Exception as e:
            print(f"   try{attempt} ERR", type(e).__name__, str(e)[:70])
            time.sleep(2)
