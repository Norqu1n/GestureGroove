import pandas as pd
import requests

URL = "http://127.0.0.1:8000/predict"
feature_cols = [f"f{i}" for i in range(63)]

# Use session 3: the model never trained on it.
df = pd.read_csv("../data/session3.csv")

# Take 20 random rows per class and send each to the server.
correct = 0
total = 0
for label, group in df.groupby("label"):
    sample = group.sample(20, random_state=1)
    hits = 0
    for _, row in sample.iterrows():
        body = {"features": [float(v) for v in row[feature_cols]]}
        reply = requests.post(URL, json=body, timeout=5).json()
        hits += reply["gesture"] == label
    print(f"{label:12s} {hits}/20 correct | last reply: {reply['gesture']} "
          f"conf={reply['confidence']} latency={reply['metadata']['latency_ms']} ms")
    correct += hits
    total += 20

print(f"\nOverall: {correct}/{total} = {correct / total:.1%}")