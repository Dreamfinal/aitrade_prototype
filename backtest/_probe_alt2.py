import requests
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"}
tests = [
    # FRED graph host (known-reachable) — does any release-date path answer here?
    "https://fred.stlouisfed.org/graph/api/series/?series_id=CPIAUCSL",
    # nasdaq datalink BLS mirror sample page (json)
    "https://data.nasdaq.com/api/v3/datasets/BLSI/CUSR0000SA0.json?rows=3",
    # a couple community econ-calendar mirrors on github raw (may 404)
    "https://raw.githubusercontent.com/nabinbarik/us-economic-calendar/main/cpi.csv",
]
for u in tests:
    try:
        r = requests.get(u, headers=UA, timeout=20)
        print(r.status_code, len(r.text), u)
        if r.ok:
            print("   ", r.text[:160].replace("\n", " "))
    except Exception as e:
        print("ERR", type(e).__name__, str(e)[:70], u)
