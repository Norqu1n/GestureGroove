import json, shutil, os
import numpy as np
import pandas as pd
import torch
import torch.nn as nn

cols = [f"s{i}" for i in range(40)]
EPOCHS = 40
N_MODELS = 5
TARGET = 0.95            # minimum precision we demand

def load(i):
    df = pd.read_csv(f"../data/swipe{i}.csv")
    X = df[cols].values.astype(np.float32).reshape(-1, 20, 2)
    y = (df["label"] == "swipe_left").values.astype(np.float32)
    return X, y

def feats(x):                      # same as training: add velocity
    v = torch.zeros_like(x)
    v[:, 1:] = (x[:, 1:] - x[:, :-1]) * 10
    return torch.cat([x, v], dim=2)

class SwipeLSTM(nn.Module):
    def __init__(self):
        super().__init__()
        self.lstm = nn.LSTM(input_size=4, hidden_size=32, batch_first=True)
        self.out = nn.Linear(32, 1)
    def forward(self, x):
        _, (h, _) = self.lstm(feats(x))
        return self.out(h[-1]).squeeze(1)

def train_one(X, y, seed):         # same recipe as train_swipe_final.py
    torch.manual_seed(seed)
    model = SwipeLSTM()
    loss_fn = nn.BCEWithLogitsLoss()
    opt = torch.optim.Adam(model.parameters(), lr=0.005)
    Xt, yt = torch.from_numpy(X), torch.from_numpy(y)
    for _ in range(EPOCHS):
        perm = torch.randperm(len(Xt))
        for i in range(0, len(Xt), 32):
            idx = perm[i:i + 32]
            xb = Xt[idx]
            scale = 1 + 0.2 * (torch.rand(len(xb), 1, 1) - 0.5)
            xb = xb * scale + 0.01 * torch.randn_like(xb)
            opt.zero_grad()
            loss_fn(model(xb), yt[idx]).backward()
            opt.step()
    return model

def ensemble_proba(models, X):
    out = []
    for m in models:
        m.eval()
        with torch.no_grad():
            out.append(torch.sigmoid(m(torch.from_numpy(X))).numpy())
    return np.mean(out, axis=0)

def prec_rec(y, pred):
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    return (tp / (tp + fp) if tp + fp else 0.0), tp / max(1, int(y.sum())), fp

data = {i: load(i) for i in [1, 2, 3, 4]}

# ---- Leave one session out ----
all_p, all_y, all_s = [], [], []
for held in [1, 2, 3, 4]:
    train_ids = [i for i in data if i != held]
    Xtr = np.concatenate([data[i][0] for i in train_ids])
    ytr = np.concatenate([data[i][1] for i in train_ids])
    models = [train_one(Xtr, ytr, s) for s in range(N_MODELS)]
    p = ensemble_proba(models, data[held][0])
    all_p.append(p); all_y.append(data[held][1].astype(int))
    all_s.append(np.full(len(p), held))
    print(f"Finished fold: held out session {held}")

P = np.concatenate(all_p); Y = np.concatenate(all_y); S = np.concatenate(all_s)

# ---- Pooled results per threshold ----
print("\nThreshold | precision | recall | false triggers (of 400) | worst-session precision")
best_t, best_rec = None, -1
for t in np.arange(0.30, 0.96, 0.05):
    pred = (P > t).astype(int)
    p, r, fp = prec_rec(Y, pred)
    worst = min(prec_rec(Y[S == s], pred[S == s])[0] for s in [1, 2, 3, 4])
    print(f"  {t:.2f}    |  {p:.3f}    | {r:.3f}  |  {fp:3d}   |  {worst:.3f}")
    if p >= TARGET and r > best_rec:
        best_t, best_rec = float(t), r

if best_t is None:
    best_t = 0.85
    print("\nNo threshold reached the precision target. Keeping 0.85.")
else:
    print(f"\nChosen threshold: {best_t:.2f}  (recall {best_rec:.3f} at precision >= {TARGET})")

# ---- Save, keeping a backup of the old config ----
if os.path.exists("swipe_config_final.json"):
    shutil.copy("swipe_config_final.json", "swipe_config_final_old.json")
json.dump({"threshold": best_t}, open("swipe_config_final.json", "w"))
print("Saved swipe_config_final.json (old one backed up as swipe_config_final_old.json)")