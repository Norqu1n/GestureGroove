import json, numpy as np, pandas as pd, requests, torch
from main import swipe_models, swipe_threshold   # reuse the exact server models

cols = [f"s{i}" for i in range(40)]
df = pd.read_csv("../data/swipe4.csv")
X = torch.tensor(df[cols].values, dtype=torch.float32).reshape(-1, 20, 2)
y = (df["label"] == "swipe_left").values

with torch.no_grad():
    p = np.mean([torch.sigmoid(m(X)).numpy() for m in swipe_models], axis=0)
pred = p > swipe_threshold
print("Direct (no server):", (pred == y).sum(), "/", len(y))
print("Missed swipes:", int((~pred & y).sum()), "| False triggers:", int((pred & ~y).sum()))
print("Threshold:", swipe_threshold)