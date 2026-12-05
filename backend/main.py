import time
import joblib
import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

import spotify

app = FastAPI()

# Allow the React page (port 5173) to call this server (port 8000).
# Browsers block cross-origin calls unless the server says it's OK.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load the trained static-gesture model ONCE, at startup.
# model.pkl contains the scaler and the MLP together.
gesture_model = joblib.load("model.pkl")


@app.get("/health")
def health():
    return {"status": "ok", "spotify_logged_in": spotify.is_logged_in()}


# ---------- Gesture prediction ----------

class PredictIn(BaseModel):
    # Exactly 63 numbers: 21 landmarks x (x, y, z), already normalized.
    features: list[float] = Field(min_length=63, max_length=63)


@app.post("/predict")
def predict(body: PredictIn):
    started = time.perf_counter()
    x = np.array(body.features, dtype=float).reshape(1, -1)

    # Probability for each class, in the model's own class order.
    probs = gesture_model.predict_proba(x)[0]
    best = int(np.argmax(probs))

    return {
        "gesture": str(gesture_model.classes_[best]),
        "confidence": round(float(probs[best]), 4),
        "metadata": {
            "probabilities": {
                str(c): round(float(p), 4)
                for c, p in zip(gesture_model.classes_, probs)
            },
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        },
    }


# ---------- Spotify (unchanged) ----------

@app.get("/login")
def login():
    return RedirectResponse(spotify.build_login_url())


@app.get("/callback")
def callback(code: str = None, state: str = None, error: str = None):
    if error or not code or not state:
        raise HTTPException(status_code=400, detail=f"Login failed: {error}")
    try:
        spotify.handle_callback(code, state)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"message": "Spotify connected. You can close this tab."}


@app.get("/current")
def current():
    try:
        return {"track": spotify.get_current_track()}
    except PermissionError:
        raise HTTPException(status_code=401, detail="Not logged in. Visit /login first")


@app.post("/playpause")
def playpause():
    try:
        response = spotify.play_pause()
    except PermissionError:
        raise HTTPException(status_code=401, detail="Not logged in. Visit /login first")
    return {"spotify_status": response.status_code}