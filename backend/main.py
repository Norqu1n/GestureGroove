
import asyncio
import json
import os
import time

import cv2
import joblib
import numpy as np
import requests
import torch
import torch.nn as nn

from dotenv import load_dotenv
from fastapi import (
    FastAPI,
    HTTPException,
    Depends,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from vision.session_manager import VisionSessionManager


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")

SUPABASE_PUBLISHABLE_KEY = (
    os.getenv("SUPABASE_PUBLISHABLE_KEY")
    or os.getenv("SUPABASE_ANON_KEY")
)

FRONTEND_URL = os.getenv(
    "FRONTEND_URL",
    "http://localhost:5173"
).rstrip("/")

bearer_scheme = HTTPBearer(auto_error=False)

app = FastAPI(title="Gesture Groove API")


# ---------------------------------------------------------
# CORS
# ---------------------------------------------------------

allowed_origins = [
    FRONTEND_URL,
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

# Remove duplicates and empty entries.
allowed_origins = list({
    origin for origin in allowed_origins if origin
})

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


# ---------------------------------------------------------
# Supabase authentication
# ---------------------------------------------------------

def verify_supabase_token(token: str):
    if not SUPABASE_URL or not SUPABASE_PUBLISHABLE_KEY:
        raise HTTPException(
            status_code=503,
            detail="Supabase authentication is not configured"
        )

    try:
        response = requests.get(
            f"{SUPABASE_URL}/auth/v1/user",
            headers={
                "apikey": SUPABASE_PUBLISHABLE_KEY,
                "Authorization": f"Bearer {token}",
            },
            timeout=10,
        )

    except requests.RequestException:
        raise HTTPException(
            status_code=503,
            detail="Could not reach the authentication service"
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired login session"
        )

    user = response.json()

    if not user.get("id"):
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication response"
        )

    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(
        bearer_scheme
    )
):
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
    ):
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    return verify_supabase_token(credentials.credentials)


# ---------------------------------------------------------
# Load gesture recognition models
# ---------------------------------------------------------

# Keep the Render start command's working directory as backend/.
gesture_model = joblib.load("model_v2.pkl")

vision_sessions = VisionSessionManager(gesture_model)


# ---------------------------------------------------------
# Swipe LSTM
# ---------------------------------------------------------

def _feats(x):
    v = torch.zeros_like(x)
    v[:, 1:] = (x[:, 1:] - x[:, :-1]) * 10

    return torch.cat([x, v], dim=2)


class SwipeLSTM(nn.Module):

    def __init__(self):
        super().__init__()

        self.lstm = nn.LSTM(
            input_size=4,
            hidden_size=32,
            batch_first=True
        )

        self.out = nn.Linear(32, 1)

    def forward(self, x):
        _, (h, _) = self.lstm(_feats(x))

        return self.out(h[-1]).squeeze(1)


swipe_models = []

swipe_states = torch.load(
    "swipe_lstm_final.pt",
    map_location="cpu"
)

for state in swipe_states:
    model = SwipeLSTM()
    model.load_state_dict(state)
    model.eval()

    swipe_models.append(model)


with open("swipe_config_final.json", "r") as file:
    swipe_threshold = json.load(file)["threshold"]


# ---------------------------------------------------------
# Health check
# ---------------------------------------------------------

@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "Gesture Groove API"
    }


# ---------------------------------------------------------
# Browser vision sessions
# ---------------------------------------------------------

@app.post("/vision/session")
def create_vision_session(
    user: dict = Depends(get_current_user)
):
    user_id = user["id"]

    session_id, _ = vision_sessions.create_session(user_id)

    return {
        "status": "session_created",
        "session_id": session_id
    }


@app.get("/vision/session/{session_id}/latest")
def get_session_latest(
    session_id: str,
    user: dict = Depends(get_current_user)
):
    user_id = user["id"]

    session = vision_sessions.get_session(
        session_id,
        user_id
    )

    if session is None:
        raise HTTPException(
            status_code=404,
            detail="Vision session not found"
        )

    return session.get_latest()


@app.delete("/vision/session/{session_id}")
def delete_vision_session(
    session_id: str,
    user: dict = Depends(get_current_user)
):
    user_id = user["id"]

    removed = vision_sessions.remove_session(
        session_id,
        user_id
    )

    if not removed:
        return {"status": "already_closed"}

    return {"status": "session_closed"}


# ---------------------------------------------------------
# Authenticated browser webcam WebSocket
# ---------------------------------------------------------

@app.websocket("/vision/ws/{session_id}")
async def vision_websocket(
    websocket: WebSocket,
    session_id: str
):

    await websocket.accept()

    user_id = None

    try:
        # The first WebSocket message must contain the
        # Supabase access token. No webcam frames are accepted
        # before authentication succeeds.

        try:
            auth_message = await asyncio.wait_for(
                websocket.receive_json(),
                timeout=10
            )

        except asyncio.TimeoutError:
            await websocket.close(
                code=4401,
                reason="Authentication timeout"
            )
            return

        if (
            not isinstance(auth_message, dict)
            or auth_message.get("type") != "auth"
            or not auth_message.get("token")
        ):
            await websocket.close(
                code=4401,
                reason="Authentication required"
            )
            return

        try:
            user = await run_in_threadpool(
                verify_supabase_token,
                auth_message["token"]
            )

        except HTTPException:
            await websocket.close(
                code=4401,
                reason="Invalid or expired login session"
            )
            return

        user_id = user["id"]

        # Confirm that this session belongs to this user.
        session = vision_sessions.get_session(
            session_id,
            user_id
        )

        if session is None:
            await websocket.close(
                code=4404,
                reason="Vision session not found"
            )
            return

        # The frontend should wait for this message before
        # sending webcam frames.
        await websocket.send_json({
            "type": "authenticated",
            "status": "ready"
        })

        while True:

            # Browser sends JPEG-encoded webcam frames.
            payload = await websocket.receive_bytes()

            if not payload:
                continue

            # Maximum frame size: 1.5 MB.
            if len(payload) > 1_500_000:
                await websocket.close(
                    code=1009,
                    reason="Frame too large"
                )
                break

            encoded = np.frombuffer(
                payload,
                dtype=np.uint8
            )

            frame = cv2.imdecode(
                encoded,
                cv2.IMREAD_COLOR
            )

            if frame is None:
                continue

            # Keep CPU-heavy MediaPipe processing off
            # the asynchronous event loop.
            await run_in_threadpool(
                session.process,
                frame
            )

            processed_frame = session.get_frame()

            if processed_frame is not None:
                await websocket.send_bytes(processed_frame)

    except WebSocketDisconnect:
        pass

    except Exception as error:
        print(
            f"Vision WebSocket error for session "
            f"{session_id}: {error}"
        )

        try:
            await websocket.close(
                code=1011,
                reason="Vision processing error"
            )
        except Exception:
            pass

    finally:
        # Only remove the session after successful authentication.
        # The manager checks ownership again before deletion.
        if user_id is not None:
            vision_sessions.remove_session(
                session_id,
                user_id
            )


# ---------------------------------------------------------
# Static gesture prediction
# ---------------------------------------------------------

class PredictIn(BaseModel):

    # 21 landmarks x (x, y, z) = 63 values.
    features: list[float] = Field(
        min_length=63,
        max_length=63
    )


@app.post("/predict")
def predict(
    body: PredictIn,
    user: dict = Depends(get_current_user)
):

    started = time.perf_counter()

    x = np.array(
        body.features,
        dtype=float
    ).reshape(1, -1)

    probs = gesture_model.predict_proba(x)[0]

    best = int(np.argmax(probs))

    return {
        "gesture": str(
            gesture_model.classes_[best]
        ),
        "confidence": round(
            float(probs[best]),
            4
        ),
        "metadata": {
            "probabilities": {
                str(c): round(float(p), 4)
                for c, p in zip(
                    gesture_model.classes_,
                    probs
                )
            },
            "latency_ms": round(
                (time.perf_counter() - started) * 1000,
                2
            ),
        },
    }


# ---------------------------------------------------------
# Swipe prediction
# ---------------------------------------------------------

class SwipeIn(BaseModel):

    # 20 time steps x (x, y) = 40 values.
    sequence: list[float] = Field(
        min_length=40,
        max_length=40
    )


@app.post("/predict_swipe")
def predict_swipe(
    body: SwipeIn,
    user: dict = Depends(get_current_user)
):

    started = time.perf_counter()

    x = torch.tensor(
        body.sequence,
        dtype=torch.float32
    ).reshape(1, 20, 2)

    with torch.no_grad():

        probabilities = [
            torch.sigmoid(model(x)).item()
            for model in swipe_models
        ]

        probability = float(
            np.mean(probabilities)
        )

    return {
        "gesture": (
            "swipe_left"
            if probability > swipe_threshold
            else "none"
        ),
        "confidence": round(probability, 4),
        "metadata": {
            "threshold": swipe_threshold,
            "latency_ms": round(
                (time.perf_counter() - started) * 1000,
                2
            ),
        },
    }


# ---------------------------------------------------------
# Spotify placeholder
# ---------------------------------------------------------
#
# IMPORTANT:
# The existing spotify.py uses ONE global Spotify account.
# It must not be exposed to all visitors of a public website.
#
# These routes deliberately return 503 until per-user
# Spotify OAuth and secure per-user token storage are ready.
#


@app.get("/current")
def current(
    user: dict = Depends(get_current_user)
):
    raise HTTPException(
        status_code=503,
        detail="Multi-user Spotify integration is not configured yet"
    )


@app.post("/control")
def control(
    user: dict = Depends(get_current_user)
):
    raise HTTPException(
        status_code=503,
        detail="Multi-user Spotify integration is not configured yet"
    )
