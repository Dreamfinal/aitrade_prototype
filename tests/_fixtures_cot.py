import pandas as pd
def sample_net_positions() -> pd.Series:
    # net = long - short ของ commercial รายสัปดาห์ (เก่า->ใหม่). ค่าใหม่สุด = สูงสุดในกรอบ -> index ~100
    return pd.Series([-50, -20, 0, 30, 60, 100], dtype="float64")
