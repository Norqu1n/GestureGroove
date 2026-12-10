import joblib
import numpy as np
import pandas as pd

cols = [f"f{i}" for i in range(63)]
names = ["session5", "session6"]
sessions = {n: pd.read_csv(f"../data/{n}.csv") for n in names}

# Check 1: class counts
print("=== Samples per class ===")
allv = pd.concat([d.assign(session=n) for n, d in sessions.items()])
print(pd.crosstab(allv["label"], allv["session"], margins=True))

# Check 2: schema, missing values, duplicates
print("\n=== Schema, NaN, duplicates ===")
for n, d in sessions.items():
    print(n, "rows:", len(d), "| features:", len(d.columns) - 1,
          "| NaN:", int(d[cols].isna().sum().sum()),
          "| duplicates:", int(d.duplicated().sum()))

# Check 3: how does the CURRENT model (trained without these) do?
model = joblib.load("model.pkl")
print("\n=== Current model on the new sessions ===")
for n, d in sessions.items():
    pred = model.predict(d[cols].values)
    print(f"\n{n}: accuracy {(pred == d['label'].values).mean():.3f}")
    print(pd.crosstab(d["label"], pred, rownames=["true"], colnames=["predicted"]))