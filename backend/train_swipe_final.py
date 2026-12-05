import json
import numpy as np
import pandas as pd
import torch
import torch.nn as nn

cols = [f"s{i}" for i in range(40)]
EPOCHS = 40
N_MODELS = 5
THRESHOLD = 0.85   # chosen earlier on sessions 1+2, not re-tuned here

# Load ALL four swipe sessions as training data.
df = pd.concat(
    [pd.read_csv(f"../data/swipe{i}.csv") for i in [1, 2, 3, 4]],
    ignore_index=True,
)
X = df[cols].values.astype(np.float32).reshape(-1, 20, 2)
y = (df["label"] == "swipe_left").values.astype(np.float32)
print("Training on:", X.shape, "| swipes:", int(y.sum()), "| non-swipes:", int((1 - y).sum()))

# Adds velocity (change per step) as extra inputs. Must match train_swipe3.py.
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
            # Same augmentation as before: random size change and small noise.
            scale = 1 + 0.2 * (torch.rand(len(xb), 1, 1) - 0.5)
            xb = xb * scale + 0.01 * torch.randn_like(xb)
            opt.zero_grad()
            loss_fn(model(xb), yt[idx]).backward()
            opt.step()
    return model

# Train 5 models with different seeds (the ensemble).
models = []
for seed in range(N_MODELS):
    models.append(train_one(X, y, seed))
    print(f"Trained model {seed + 1}/{N_MODELS}")

torch.save([m.state_dict() for m in models], "swipe_lstm_final.pt")
json.dump({"threshold": THRESHOLD}, open("swipe_config_final.json", "w"))
print("Saved swipe_lstm_final.pt and swipe_config_final.json")