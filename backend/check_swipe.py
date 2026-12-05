import pandas as pd
import numpy as np

sessions = {}
for name in ["swipe1", "swipe2", "swipe3"]:
    df = pd.read_csv(f"../data/{name}.csv")
    df["session"] = name
    sessions[name] = df
all_data = pd.concat(sessions.values())

# Check 1: class counts per session
print("=== Samples per class ===")
print(pd.crosstab(all_data["label"], all_data["session"], margins=True))

# Check 2: shape and missing values (expect 40 features, 0 NaN)
print("\n=== Shape and missing values ===")
cols = [f"s{i}" for i in range(40)]
for name, df in sessions.items():
    print(name, "rows:", len(df), "| features:", len(df.columns) - 2,
          "| NaN:", int(df[cols].isna().sum().sum()))

# Check 3: does swipe_left really move one way? (direction sanity check)
# Features are x0,y0,x1,y1,... so the last x is s38 and the last y is s39.
print("\n=== Net horizontal movement (last x minus first x, which is 0) ===")
print(all_data.groupby("label")["s38"].describe()[["count", "mean", "min", "max"]])

# Check 4: swipe_left samples that did NOT move in the expected direction
sl = all_data[all_data["label"] == "swipe_left"]
print("\nswipe_left with weak or wrong-way movement (|dx| < 0.10 or wrong sign):")
print(sl.groupby("session")["s38"].apply(lambda s: int(((s < 0.10)).sum())))