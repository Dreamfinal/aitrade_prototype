import io, zipfile, requests, pandas as pd
def load_zip(url):
    r = requests.get(url, timeout=60); r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content)); name = z.namelist()[0]
    df = pd.read_csv(z.open(name), low_memory=False, nrows=5)
    df.columns = [c.strip() for c in df.columns]
    return df, name
for tag, url in [("LEG","https://www.cftc.gov/files/dea/history/deacot2025.zip"),
                 ("DIS","https://www.cftc.gov/files/dea/history/fut_disagg_txt_2025.zip")]:
    df, name = load_zip(url)
    print(f"\n### {tag} file={name}")
    for c in df.columns:
        cl = c.lower()
        if any(k in cl for k in ["date","market","code","name","money","prod_merc","producer","noncomm","commercial"]):
            print(" ", repr(c))
