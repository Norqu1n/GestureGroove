import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import confusion_matrix, classification_report

torch.manual_seed(42)
np.random.seed(42)

cols = [f"s{i}" for i in range(40)]

def load(names):
    df = pd.concat([pd.read_csv(f"../data/{n}.csv") for n in names], ignore_index=True)
    X = df[cols].values.astype(np.float32).reshape(-1, 20, 2)   # (samples, 20 steps, x/y)
    y = (df["label"] == "swipe_left").values.astype(np.float32)  # 1 = swipe, 0 = not
    return X, y

X_train, y_train = load(["swipe1", "swipe2"])
X_test, y_test = load(["swipe3"])
print("Train:", X_train.shape, "Test:", X_test.shape)

class SwipeLSTM(nn.Module):
    def __init__(self):
        super().__init__()
        self.lstm = nn.LSTM(input_size=2, hidden_size=32, batch_first=True)
        self.out = nn.Linear(32, 1)

    def forward(self, x):
        _, (h, _) = self.lstm(x)        # h = memory after the last time step
        return self.out(h[-1]).squeeze(1)  # one score per sample

model = SwipeLSTM()
# pos_weight=2 because there are twice as many negatives as positives.
loss_fn = nn.BCEWithLogitsLoss(pos_weight=torch.tensor(2.0))
opt = torch.optim.Adam(model.parameters(), lr=0.005)

Xt, yt = torch.from_numpy(X_train), torch.from_numpy(y_train)
for epoch in range(150):
    model.train()
    perm = torch.randperm(len(Xt))
    for i in range(0, len(Xt), 32):
        idx = perm[i:i + 32]
        opt.zero_grad()
        loss = loss_fn(model(Xt[idx]), yt[idx])
        loss.backward()
        opt.step()
    if (epoch + 1) % 30 == 0:
        print(f"epoch {epoch + 1}  last batch loss {loss.item():.4f}")

# ---- LSTM on session 3 ----
model.eval()
with torch.no_grad():
    prob = torch.sigmoid(model(torch.from_numpy(X_test))).numpy()
pred_lstm = (prob > 0.5).astype(int)
y_int = y_test.astype(int)
print("\n=== LSTM on session 3 ===")
print(confusion_matrix(y_int, pred_lstm))
print(classification_report(y_int, pred_lstm, target_names=["no_swipe", "swipe_left"], digits=3))

# ---- Rule-based detector on the same windows ----
# Same thresholds as swipe.js, applied to each 20-step window (0.6 s).
def rule(window):
    x, y = window[:, 0], window[:, 1]
    si = int(np.argmin(x))
    seg = window[si:]
    if len(seg) < 4:
        return 0
    dx = seg[-1, 0] - seg[0, 0]
    dy = abs(seg[-1, 1] - seg[0, 1])
    speed = dx / 0.6
    fwd = np.sum(np.diff(seg[:, 0]) > 0) / (len(seg) - 1)
    return int(dx > 0.18 and speed > 0.6 and dy < dx * 0.6 and fwd >= 0.7)

pred_rule = np.array([rule(w) for w in X_test])
print("=== Rules on session 3 ===")
print(confusion_matrix(y_int, pred_rule))
print(classification_report(y_int, pred_rule, target_names=["no_swipe", "swipe_left"], digits=3))

torch.save(model.state_dict(), "swipe_lstm.pt")
print("Saved swipe_lstm.pt")