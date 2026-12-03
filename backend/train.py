import pandas as pd

# The five classes. Fixing the order keeps results consistent.
CLASSES = ["open_palm", "thumbs_up", "two_fingers", "pinch", "none"]

def load(name):
    # Read one session CSV: column 'label' plus f0..f62.
    return pd.read_csv(f"../data/{name}.csv")

# Training data = sessions 1 and 2 (right hand, then left hand).
train_df = pd.concat([load("session1"), load("session2")], ignore_index=True)

# Test data = session 3, never used for training or tuning.
test_df = load("session3")

# Split each table into X (63 numbers per sample) and y (the label).
feature_cols = [f"f{i}" for i in range(63)]
X_train = train_df[feature_cols].values
y_train = train_df["label"].values
X_test = test_df[feature_cols].values
y_test = test_df["label"].values

print("Train:", X_train.shape, "| Test:", X_test.shape)
print("Train classes:", dict(pd.Series(y_train).value_counts()))
print("Test classes: ", dict(pd.Series(y_test).value_counts()))



import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import SVC
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import GroupKFold, cross_val_score

# Which session each training row came from: the "group" for GroupKFold.
groups = np.array(["session1"] * 900 + ["session2"] * 900)

models = {
    "RandomForest": RandomForestClassifier(n_estimators=200, random_state=42),
    "SVM": make_pipeline(StandardScaler(), SVC(kernel="rbf", C=10, random_state=42)),
    "MLP": make_pipeline(
        StandardScaler(),
        MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=500, random_state=42),
    ),
}

# Cross-validate by session: train on one, validate on the other.
cv = GroupKFold(n_splits=2)
print("\n=== Cross-validation by session (accuracy) ===")
for name, model in models.items():
    scores = cross_val_score(model, X_train, y_train, groups=groups, cv=cv)
    print(f"{name:13s} folds={np.round(scores, 3)}  mean={scores.mean():.3f}")


from sklearn.metrics import classification_report, confusion_matrix, ConfusionMatrixDisplay
import matplotlib
matplotlib.use("Agg")            # draw to a file, no window needed
import matplotlib.pyplot as plt

print("\n=== Final test on session 3 (held-out) ===")
fitted = {}
for name, model in models.items():
    model.fit(X_train, y_train)               # train on sessions 1+2
    pred = model.predict(X_test)              # predict session 3
    acc = (pred == y_test).mean()
    fitted[name] = model
    print(f"\n{name}: accuracy = {acc:.3f}")
    print(confusion_matrix(y_test, pred, labels=CLASSES))
    print(classification_report(y_test, pred, labels=CLASSES, digits=3))

    # Save a picture of the confusion matrix.
    fig, ax = plt.subplots(figsize=(6, 5))
    ConfusionMatrixDisplay.from_predictions(
        y_test, pred, labels=CLASSES, ax=ax, xticks_rotation=30, cmap="Greens"
    )
    ax.set_title(f"{name} on session 3")
    fig.tight_layout()
    fig.savefig(f"../notebooks/confusion_{name}.png", dpi=120)
    plt.close(fig)


import joblib

best = fitted["MLP"]
joblib.dump(best, "model.pkl")
joblib.dump(CLASSES, "classes.pkl")
print("\nSaved model.pkl and classes.pkl")