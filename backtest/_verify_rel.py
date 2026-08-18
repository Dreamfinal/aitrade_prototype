import pandas as pd
df = pd.read_csv("backtest/data/cot_gold.csv",
                 parse_dates=["date", "release_date"])
df["rwd"] = df["release_date"].dt.day_name().str[:3]
df["gap"] = (df["release_date"] - df["date"]).dt.days
print("release weekday counts:", df["rwd"].value_counts().to_dict())
print("gap-days counts:", df["gap"].value_counts().sort_index().to_dict())
print("\nnon-Friday releases (holiday-shifted):")
for _, r in df[df["release_date"].dt.weekday != 4].iterrows():
    print(f"  report {r['date'].date()} ({r['date'].day_name()[:3]}) -> release {r['release_date'].date()} ({r['rwd']}) gap={r['gap']}d")
print("\ntail 4 rows:")
print(df[["date","net","release_date"]].tail(4).to_string(index=False))
print("\nshutdown window rows:")
print(df[(df.date>='2018-12-24')&(df.date<='2019-01-29')][["date","net","release_date"]].to_string(index=False))
print("\ninvariant release>=date all rows:", bool((df["release_date"]>=df["date"]).all()))
