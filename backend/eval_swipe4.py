import json
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import confusion_matrix, classification_report

cols = [f"s{i}" for i in range(40)]

# Same model definition as train_swipe3.py (must match to load the weights).
def feats(x):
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

# Load session 4.
df = pd.read_csv("../data/swipe4.csv")
print("Session 4 class counts:", dict(df["label"].value_counts()))
X = df[cols].values.astype(np.float32).reshape(-1, 20, 2)
y = (df["label"] == "swipe_left").values.astype(int)

# Load the saved ensemble and its threshold. No retraining.
cfg = json.load(open("swipe_config2.json"))
states = torch.load("swipe_lstm_ens.pt")
probs = []
for s in states:
    m = SwipeLSTM()
    m.load_state_dict(s)
    m.eval()
    with torch.no_grad():
        probs.append(torch.sigmoid(m(torch.from_numpy(X))).numpy())
p = np.mean(probs, axis=0)

pred_lstm = (p > cfg["threshold"]).astype(int)
pred_rule = np.array([rule(w) for w in X])

for title, pred in [("Ensemble LSTM on session 4", pred_lstm),
                    ("Rules on session 4", pred_rule)]:
    print(f"\n=== {title} ===")
    print(confusion_matrix(y, pred))
    print(classification_report(y, pred, target_names=["no_swipe", "swipe_left"], digits=3))