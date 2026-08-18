import io, zipfile, requests, pandas as pd
GOLD = "088691"
KNOWN = {"2019-01-08": -121187, "2019-01-15": -108113,
         "2025-01-07": -278646, "2025-01-14": -302452, "2025-07-01": -236069}

def load(url):
    r = requests.get(url, timeout=90); r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content))
    df = pd.read_csv(z.open(z.namelist()[0]), low_memory=False)
    df.columns = [c.strip() for c in df.columns]
    return df

def legacy(df):
    d = df[df["CFTC Contract Market Code"].astype(str).str.zfill(6) == GOLD].copy()
    d["rd"] = pd.to_datetime(d["As of Date in Form YYYY-MM-DD"]).dt.strftime("%Y-%m-%d")
    d = d.set_index("rd")
    d["NCnet"] = d["Noncommercial Positions-Long (All)"] - d["Noncommercial Positions-Short (All)"]
    d["Commnet"] = d["Commercial Positions-Long (All)"] - d["Commercial Positions-Short (All)"]
    d["NConly_net_incl_spread"] = d["NCnet"]  # spreading is long==short, nets 0
    return d

def disagg(df):
    d = df[df["CFTC_Contract_Market_Code"].astype(str).str.zfill(6) == GOLD].copy()
    d["rd"] = pd.to_datetime(d["Report_Date_as_YYYY-MM-DD"]).dt.strftime("%Y-%m-%d")
    d = d.set_index("rd")
    d["MMnet"] = d["M_Money_Positions_Long_All"] - d["M_Money_Positions_Short_All"]
    d["PMnet"] = d["Prod_Merc_Positions_Long_All"] - d["Prod_Merc_Positions_Short_All"]
    return d

for tag, url, fn, cols in [
    ("Leg2025", "https://www.cftc.gov/files/dea/history/deacot2025.zip", legacy, ["NCnet","Commnet"]),
    ("Leg2019", "https://www.cftc.gov/files/dea/history/deacot2019.zip", legacy, ["NCnet","Commnet"]),
    ("Dis2025", "https://www.cftc.gov/files/dea/history/fut_disagg_txt_2025.zip", disagg, ["MMnet","PMnet"]),
    ("Dis2019", "https://www.cftc.gov/files/dea/history/fut_disagg_txt_2019.zip", disagg, ["MMnet","PMnet"]),
]:
    d = fn(load(url))
    print(f"\n=== {tag} gold_rows={len(d)}")
    for rd, exp in KNOWN.items():
        if rd not in d.index: continue
        row = d.loc[rd]
        cand = {}
        for c in cols:
            v = int(row[c]); cand[c] = v; cand["-"+c] = -v
        hit = [k for k, v in cand.items() if v == exp]
        print(f"  {rd} exp={exp} {cand} MATCH={hit}")
