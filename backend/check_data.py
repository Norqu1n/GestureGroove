import pandas as pd
import numpy as np

# Load each session and tag it with its name.
sessions = {}
for name in ["session1", "session2", "session3"]:
    df = pd.read_csv(f"../data/{name}.csv")
    df["session"] = name
    sessions[name] = df

# --- Check 1: samples per class, per session ---
print("=== Samples per class ===")
all_data = pd.concat(sessions.values())
print(pd.crosstab(all_data["label"], all_data["session"], margins=True))

# --- Check 2: shape and broken values ---
print("\n=== Shape and missing values ===")
for name, df in sessions.items():
    feats = df.drop(columns=["label", "session"])
    print(name, "rows:", len(df), "| columns:", feats.shape[1],
          "| NaN:", int(feats.isna().sum().sum()))

# --- Check 3: duplicate rows ---
print("\n=== Exact duplicate rows ===")
for name, df in sessions.items():
    print(name, int(df.drop(columns=["session"]).duplicated().sum()))

# --- Check 4: suspicious samples (possible wrong labels) ---
# For each class, find the average shape, then measure how far each
# sample is from it. Samples very far from their own class average
# may be labelled wrongly.
print("\n=== Possible label errors (outliers) ===")
feature_cols = [c for c in all_data.columns if c.startswith("f")]
train = all_data[all_data["session"] != "session3"]
for label, group in train.groupby("label"):
    X = group[feature_cols].values
    center = np.median(X, axis=0)
    dist = np.linalg.norm(X - center, axis=1)
    cutoff = dist.mean() + 3 * dist.std()
    flagged = int((dist > cutoff).sum())
    print(f"{label:12s} samples={len(X):4d}  flagged={flagged}")