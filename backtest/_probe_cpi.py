import requests
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                     "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
urls = [
    "https://www.bls.gov/schedule/archives/cpi_nr.htm",
    "https://www.bls.gov/schedule/news_release/cpi.htm",
    "https://www.bls.gov/schedule/archives/all_nr.htm",
]
for u in urls:
    try:
        r = requests.get(u, headers=UA, timeout=30)
        t = r.text
        print(r.status_code, len(t), u)
        if r.status_code == 200:
            i = t.lower().find("cpi")
            print("   snippet:", " ".join(t[i-40:i+200].split())[:200])
    except Exception as e:
        print("ERR", type(e).__name__, str(e)[:100], u)
