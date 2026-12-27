import time
from fastapi.responses import StreamingResponse
import threading
import os
import threading
from fastapi import Request
import subprocess
import requests
from vision.camera_service import CameraService
import json
import torch
import torch.nn as nn
import joblib
import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

import spotify

app = FastAPI()
camera_service = CameraService()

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
gesture_model = joblib.load("model_v2.pkl")
# ---- Swipe ensemble (must match train_swipe_final.py exactly) ----
def _feats(x):
    v = torch.zeros_like(x)
    v[:, 1:] = (x[:, 1:] - x[:, :-1]) * 10   # velocity per step
    return torch.cat([x, v], dim=2)

class SwipeLSTM(nn.Module):
    def __init__(self):
        super().__init__()
        self.lstm = nn.LSTM(input_size=4, hidden_size=32, batch_first=True)
        self.out = nn.Linear(32, 1)
    def forward(self, x):
        _, (h, _) = self.lstm(_feats(x))
        return self.out(h[-1]).squeeze(1)

swipe_models = []
for state in torch.load("swipe_lstm_final.pt"):
    m = SwipeLSTM()
    m.load_state_dict(state)
    m.eval()                                   # inference mode
    swipe_models.append(m)
swipe_threshold = json.load(open("swipe_config_final.json"))["threshold"]

SHUTDOWN_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}


@app.post("/shutdown")
def shutdown(request: Request):
    # Stopping the app is dangerous, so only the dashboard on THIS computer may do it.
    # A random website cannot: the custom header forces a CORS preflight, which only
    # our own frontend origin passes, and we check the origin and client address too.
    client = request.client.host if request.client else ""
    origin = request.headers.get("origin", "")

    if client not in ("127.0.0.1", "::1"):
        raise HTTPException(status_code=403, detail="Local requests only")
    if origin not in SHUTDOWN_ORIGINS:
        raise HTTPException(status_code=403, detail="Origin not allowed")
    if request.headers.get("x-gesturegroove") != "shutdown":
        raise HTTPException(status_code=403, detail="Missing header")

    def stop():
        try:
            camera_service.stop()      # release the webcam first
        finally:
            os._exit(0)                # then end the whole process

    # Wait half a second so this reply reaches the browser before we exit.
    threading.Timer(0.5, stop).start()
    return {"status": "shutting_down"}

@app.get("/health")
def health():
    return {"status": "ok", "spotify_logged_in": spotify.is_logged_in()}

@app.post("/vision/start")
def start_vision():
    camera_service.start()
    return {"status": "camera_started"}


@app.post("/vision/stop")
def stop_vision():
    camera_service.stop()
    return {"status": "camera_stopped"}


@app.get("/vision/latest")
def get_latest_vision():
    return camera_service.get_latest()


def generate_video():
    last = None
    idle_since = time.monotonic()

    while True:
        frame = camera_service.get_frame()

        # Only send NEW frames, and don't spin the CPU while waiting.
        if frame is None or frame is last:
            if time.monotonic() - idle_since > 10:
                return          # camera stopped: end this stream
            time.sleep(0.01)
            continue

        last = frame
        idle_since = time.monotonic()
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            + frame
            + b"\r\n"
        )


@app.get("/video_feed")
def video_feed():
    return StreamingResponse(
        generate_video(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )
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
#---------------- Swipe prediction ----------------
class SwipeIn(BaseModel):
    # 20 time steps x (x, y), flattened: x0,y0,x1,y1,...
    sequence: list[float] = Field(min_length=40, max_length=40)


@app.post("/predict_swipe")
def predict_swipe(body: SwipeIn):
    started = time.perf_counter()
    x = torch.tensor(body.sequence, dtype=torch.float32).reshape(1, 20, 2)
    with torch.no_grad():
        # Average the 5 models' probabilities.
        p = float(np.mean([torch.sigmoid(m(x)).item() for m in swipe_models]))
    return {
        "gesture": "swipe_left" if p > swipe_threshold else "none",
        "confidence": round(p, 4),
        "metadata": {
            "threshold": swipe_threshold,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        },
    }
# ---------- Spotify (unchanged) ----------

@app.get("/login")
def login():
    if spotify.ensure_authenticated():
        return RedirectResponse("http://127.0.0.1:5173")

    return RedirectResponse(spotify.build_login_url())


@app.get("/callback")
def callback(code: str = None, state: str = None, error: str = None):
    if error or not code or not state:
        raise HTTPException(status_code=400, detail=f"Login failed: {error}")

    try:
        spotify.handle_callback(code, state)
    except (ValueError, requests.RequestException) as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        subprocess.Popen(
            ["/usr/bin/spotify"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True
        )
    except Exception as e:
        print(f"Could not launch Spotify desktop: {e}")

    return RedirectResponse("http://127.0.0.1:5173")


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

    # The doc's mapping: gesture -> action.
GESTURE_ACTIONS = {
    "open_palm": "play_pause",
    "thumbs_up": "like",
    "two_fingers": "next",
    "swipe_left": "previous",
    "pinch": "mute_toggle",
}
HANDLERS = {
    "play_pause": spotify.play_pause,
    "like": spotify.like_current,
    "next": spotify.next_track,
    "previous": spotify.previous_track,
    "mute_toggle": spotify.toggle_mute,
}


class ControlIn(BaseModel):
    gesture: str
    action: str | None = None      # optional: defaults to the doc's mapping


@app.post("/control")
def control(body: ControlIn):
    action = body.action or GESTURE_ACTIONS.get(body.gesture)
    if action not in HANDLERS:
        return {"status": "ignored", "current_track": None}
    try:
        response = HANDLERS[action]()
        track = spotify.get_current_track()
    except PermissionError:
        return {"status": "not_logged_in", "current_track": None}

    if response is None:
        status = "no_device_or_unsupported"
    elif response.status_code in (200, 202, 204):
        status = "ok"
    elif response.status_code == 404:
        status = "no_active_device"
    elif response.status_code == 403:
        status = "forbidden_or_premium_required"
        print("Spotify 403 body:", response.text)
    elif response.status_code == 429:
        status = "rate_limited"
    else:
        status = f"error_{response.status_code}"
    return {"status": status, "current_track": track}