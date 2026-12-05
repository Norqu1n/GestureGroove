import pandas as pd, requests
cols = [f"s{i}" for i in range(40)]
df = pd.read_csv("../data/swipe4.csv")        # session 4: used for the 92% score
hits = 0
for _, row in df.iterrows():
    r = requests.post("http://127.0.0.1:8000/predict_swipe",
                      json={"sequence": [float(v) for v in row[cols]]}).json()
    hits += (r["gesture"] == "swipe_left") == (row["label"] == "swipe_left")
print(f"{hits}/{len(df)} correct")