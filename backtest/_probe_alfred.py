import requests
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"}
tests = [
    "https://alfred.stlouisfed.org/graph/alfredgraph.csv?id=CPIAUCSL",
    "https://alfred.stlouisfed.org/series/downloaddata?seid=CPIAUCSL",
    "https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCSL",  # known reachable baseline
]
for u in tests:
    try:
        r = requests.get(u, headers=UA, timeout=30)
        print(r.status_code, len(r.text), u)
        if r.ok:
            print("   head:", repr(r.text[:200]))
    except Exception as e:
        print("ERR", type(e).__name__, str(e)[:70], u)
