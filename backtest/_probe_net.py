import requests
for url in [
    "https://www.cftc.gov/files/dea/history/deacot2025.zip",
    "https://www.cftc.gov/files/dea/history/fut_disagg_txt_2025.zip",
    "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10",
]:
    try:
        r = requests.get(url, timeout=25, stream=True)
        print(r.status_code, r.headers.get("content-length"), url)
    except Exception as e:
        print("ERR", type(e).__name__, str(e)[:120], url)
