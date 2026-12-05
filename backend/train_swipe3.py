import json
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import confusion_matrix, classification_report

cols = [f"s{i}" for i in range(40)]
EPOCHS = 40
N_MODELS = 5

def load(names):
    df = pd.concat([pd.read_csv(f"../data/{n}.csv") for n in names], ignore_index=True)
    X = df[cols].values.astype(np.float32).reshape(-1, 20, 2)
    y = (df["label"] == "swipe_left").values.astype(np.float32)
    return X, y

def feats(x):
    # x: (batch, 20, 2) positions. Add velocity = change per step.
    v = torch.zeros_like(x)
    v[:, 1:] = (x[:, 1:] - x[:, :-1]) * 10    # x10 so it has a similar size
    return torch.cat([x, v], dim=2)            # (batch, 20, 4)

class SwipeLSTM(nn.Module):
    def __init__(self):
        super().__init__()
        self.lstm = nn.LSTM(input_size=4, hidden_size=32, batch_first=True)
        self.out = nn.Linear(32, 1)
    def forward(self, x):
        _, (h, _) = self.lstm(feats(x))
        return self.out(h[-1]).squeeze(1)

def train_one(X, y, seed):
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

def train_ensemble(X, y):
    return [train_one(X, y, seed) for seed in range(N_MODELS)]

def proba(models, X):
    ps = []
    for m in models:
        m.eval()
        with torch.no_grad():
            ps.append(torch.sigmoid(m(torch.from_numpy(X))).numpy())
    return np.mean(ps, axis=0)            # average the 5 models

def rule(window):
    x = window[:, 0]
    si = int(np.argmin(x))
    seg = window[si:]
    if len(seg) < 4:
        return 0
    dx = seg[-1, 0] - seg[0, 0]
    dy = abs(seg[-1, 1] - seg[0, 1])
    fwd = np.sum(np.diff(seg[:, 0]) > 0) / (len(seg) - 1)
    return int(dx > 0.18 and dx / 0.6 > 0.6 and dy < dx * 0.6 and fwd >= 0.7)

def prec_rec(y, pred):
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    return (tp / (tp + fp) if tp + fp else 0.0), tp / y.sum()

def report(title, y, pred):
    print(f"\n=== {title} ===")
    print(confusion_matrix(y, pred))
    print(classification_report(y, pred, target_names=["no_swipe", "swipe_left"], digits=3))

# ---- 1. Choose settings using sessions 1 and 2 ONLY ----
X1, y1 = load(["swipe1"])
X2, y2 = load(["swipe2"])
oof_p = np.concatenate([proba(train_ensemble(X1, y1), X2),
                        proba(train_ensemble(X2, y2), X1)])
oof_X = np.concatenate([X2, X1])
oof_y = np.concatenate([y2, y1]).astype(int)
oof_rule = np.array([rule(w) for w in oof_X])

p, r = prec_rec(oof_y, oof_rule)
print(f"Rules alone (sessions 1+2): precision {p:.3f} recall {r:.3f}")

TARGET = 0.97   # minimum precision we demand
best_t, best_rec = 0.9, -1
print("\nLSTM alone:")
for t in np.arange(0.30, 0.99, 0.05):
    p, r = prec_rec(oof_y, (oof_p > t).astype(int))
    print(f"  t={t:.2f} precision {p:.3f} recall {r:.3f}")
    if p >= TARGET and r > best_rec:
        best_t, best_rec = float(t), r

best_g, best_rec = 0.9, -1
print("\nRules OR (LSTM > gate):")
for g in np.arange(0.50, 0.99, 0.05):
    pred = (oof_rule | (oof_p > g)).astype(int)
    p, r = prec_rec(oof_y, pred)
    print(f"  gate={g:.2f} precision {p:.3f} recall {r:.3f}")
    if p >= TARGET and r > best_rec:
        best_g, best_rec = float(g), r
print(f"\nChosen: LSTM threshold {best_t:.2f}, gate {best_g:.2f}")

# ---- 2. Train on sessions 1+2, test once on session 3 ----
X_train, y_train = load(["swipe1", "swipe2"])
X_test, y_test = load(["swipe3"])
models = train_ensemble(X_train, y_train)
p3 = proba(models, X_test)
y_int = y_test.astype(int)
pred_rule = np.array([rule(w) for w in X_test])

report("Ensemble LSTM on session 3", y_int, (p3 > best_t).astype(int))
report("Rules on session 3", y_int, pred_rule)
report("Rules OR gated LSTM on session 3", y_int, (pred_rule | (p3 > best_g)).astype(int))

torch.save([m.state_dict() for m in models], "swipe_lstm_ens.pt")
json.dump({"threshold": best_t, "gate": best_g}, open("swipe_config2.json", "w"))
print("\nSaved swipe_lstm_ens.pt and swipe_config2.json")