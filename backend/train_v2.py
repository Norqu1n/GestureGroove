import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import SVC
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import LeaveOneGroupOut, cross_val_score
from sklearn.metrics import classification_report, confusion_matrix

CLASSES = ["open_palm", "thumbs_up", "two_fingers", "pinch", "none"]
cols = [f"f{i}" for i in range(63)]

def load(n):
    return pd.read_csv(f"../data/session{n}.csv")

# Training data: sessions 1, 2, 5. The group = which session a row came from.
train_df = pd.concat([load(1), load(2), load(5)], ignore_index=True)
groups = np.array([1] * len(load(1)) + [2] * len(load(2)) + [5] * len(load(5)))
X, y = train_df[cols].values, train_df["label"].values
print("Training:", X.shape)

models = {
    "RandomForest": RandomForestClassifier(n_estimators=200, random_state=42),
    "SVM": make_pipeline(StandardScaler(), SVC(kernel="rbf", C=10, probability=True, random_state=42)),
    "MLP": make_pipeline(StandardScaler(),
                         MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=500, random_state=42)),
}

# ---- Choose the model: leave-one-session-out on training sessions only ----
print("\n=== Leave-one-session-out on sessions 1, 2, 5 ===")
scores = {}
for name, m in models.items():
    s = cross_val_score(m, X, y, groups=groups, cv=LeaveOneGroupOut())
    scores[name] = s.mean()
    print(f"{name:13s} folds (held out 1, 2, 5) = {np.round(s, 3)}  mean = {s.mean():.3f}")
best_name = max(scores, key=scores.get)
print("\nChosen:", best_name)

# ---- Train the winner, test once on sessions 3 and 6 ----
best = models[best_name]
best.fit(X, y)
for n, label in [(3, "old conditions"), (6, "NEW conditions: back of hand, fists")]:
    d = load(n)
    pred = best.predict(d[cols].values)
    print(f"\n=== Session {n} ({label}): accuracy {(pred == d['label'].values).mean():.3f} ===")
    print(confusion_matrix(d["label"], pred, labels=CLASSES))
    print(classification_report(d["label"], pred, labels=CLASSES, digits=3))

# Saved under new names, so the old model stays as a fallback.
joblib.dump(best, "model_v2.pkl")
print("Saved model_v2.pkl (model.pkl unchanged)")