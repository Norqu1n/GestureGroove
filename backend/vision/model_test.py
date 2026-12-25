from pathlib import Path
import joblib

MODEL_PATH = Path(__file__).resolve().parents[1] / "model_v2.pkl"

print("Loading gesture model...")

model = joblib.load(MODEL_PATH)

print("\nModel loaded successfully!")
print("Model type:", type(model))
print("Expected features:", model.n_features_in_)
print("Gesture classes:", model.classes_)