import json
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import confusion_matrix, classification_report

cols = [f"s{i}" for i in range(40)]
EPOCHS = 40

def load(names):
    df = pd.concat([pd.read_csv(f"../data/{n}.csv") for n in names], ignore_index=True)
    X = df[cols].values.astype(np.float32).reshape(-1, 20, 2)
    y = (df["label"] == "swipe_left").values.astype(np.float32)
    return X, y

class SwipeLSTM(nn.Module):
    def __init__(self):
        super().__init__()
        self.lstm = nn.LSTM(input_size=2, hidden_size=32, batch_first=True)
        self.out = nn.Linear(32, 1)
    def forward(self, x):
        _, (h, _) = self.lstm(x)
        return self.out(h[-1]).squeeze(1)

def train(X, y, seed=42):
    torch.manual_seed(seed)
    model = SwipeLSTM()
    loss_fn = nn.BCEWithLogitsLoss()               # plain loss, no pos_weight
    opt = torch.optim.Adam(model.parameters(), lr=0.005)
    Xt, yt = torch.from_numpy(X), torch.from_numpy(y)
    for _ in range(EPOCHS):
        perm = torch.randperm(len(Xt))
        for i in range(0, len(Xt), 32):
            idx = perm[i:i + 32]
            xb = Xt[idx]
            # Augmentation: random size change (+-10%) and small noise,
            # new every epoch, so the model never sees identical data twice.
            scale = 1 + 0.2 * (torch.rand(len(xb), 1, 1) - 0.5)
            xb = xb * scale + 0.01 * torch.randn_like(xb)
            opt.zero_grad()
            loss_fn(model(xb), yt[idx]).backward()
            opt.step()
    return model

def proba(model, X):
    model.eval()
    with torch.no_grad():
        return torch.sigmoid(model(torch.from_numpy(X))).numpy()

# Same thresholds as swipe.js, applied to a 20-step window.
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

def report(title, y, pred):
    print(f"\n=== {title} ===")
    print(confusion_matrix(y, pred))
    print(classification_report(y, pred, target_names=["no_swipe", "swipe_left"], digits=3))

# ---- 1. Choose the threshold using sessions 1 and 2 ONLY ----
X1, y1 = load(["swipe1"])
X2, y2 = load(["swipe2"])
oof_p = np.concatenate([proba(train(X1, y1), X2), proba(train(X2, y2), X1)])
oof_y = np.concatenate([y2, y1]).astype(int)

best_t, best_recall = 0.5, -1
for t in np.arange(0.30, 0.96, 0.05):
    pred = (oof_p > t).astype(int)
    tp = int(((pred == 1) & (oof_y == 1)).sum())
    fp = int(((pred == 1) & (oof_y == 0)).sum())
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / oof_y.sum()
    print(f"threshold {t:.2f}  precision {precision:.3f}  recall {recall:.3f}")
    if precision >= 0.95 and recall > best_recall:
        best_t, best_recall = float(t), recall
print("Chosen threshold:", round(best_t, 2))

# ---- 2. Train the final model on sessions 1+2, test once on session 3 ----
X_train, y_train = load(["swipe1", "swipe2"])
X_test, y_test = load(["swipe3"])
model = train(X_train, y_train)
p = proba(model, X_test)
y_int = y_test.astype(int)

pred_lstm = (p > best_t).astype(int)
pred_rule = np.array([rule(w) for w in X_test])
pred_both = pred_lstm & pred_rule        # fire only if BOTH agree

report("Tuned LSTM on session 3", y_int, pred_lstm)
report("Rules on session 3", y_int, pred_rule)
report("LSTM AND Rules on session 3", y_int, pred_both)

torch.save(model.state_dict(), "swipe_lstm.pt")
json.dump({"threshold": best_t}, open("swipe_config.json", "w"))
print("\nSaved swipe_lstm.pt and swipe_config.json")