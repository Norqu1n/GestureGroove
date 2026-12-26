<div align="center">

# 🎵 GestureGroove
### **AI Gesture-Controlled Spotify**
*Control your music without touching your phone or keyboard. Hand landmarks, a self-trained classifier and the Spotify Web API.*

[![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)]()
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)]()
[![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)]()
[![Vite](https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white)]()
[![MediaPipe](https://img.shields.io/badge/MediaPipe-0097A7?style=for-the-badge)]()
[![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white)]()
[![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?style=for-the-badge&logo=scikit-learn&logoColor=white)]()
[![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white)]()
[![Spotify](https://img.shields.io/badge/Spotify_Web_API-1DB954?style=for-the-badge&logo=spotify&logoColor=white)]()

---

### 🎥 **DEMO**
> ▶️ **[Watch the demo video](TODO-add-link)**

---

</div>

## 📌 Problem & Overview

Controlling music usually means reaching for a phone or keyboard. **GestureGroove** lets you play, pause, skip, like and mute Spotify with hand gestures shown to a webcam.

A MediaPipe hand landmarker extracts 21 landmarks per frame. They are normalized and classified by a model trained on a **gesture dataset I collected myself**. Swipe is *motion*, which a single-frame classifier cannot see, so it has its own detector: a rule plus an LSTM ensemble. A filter turns the noisy per-frame predictions into rare, deliberate actions, which are sent to Spotify through OAuth-authenticated Web API calls.

---

## ✋ Gesture Controls

| Gesture | Action | Detected by |
| :--- | :--- | :--- |
| ✋ **Open palm** | Play / Pause | SVM classifier |
| 👍 **Thumbs up** | Like song | SVM classifier |
| ✌️ **Two fingers** | Next track | SVM classifier |
| 👈 **Swipe left** | Previous track | Start-to-end rule + LSTM ensemble |
| 🤏 **Pinch** | Mute / Unmute | SVM classifier |

A sixth class, `none` (fists, relaxed hands, half-formed gestures), exists so an idle hand never triggers anything.

---

## 🚀 Core Modules

### 1. 🎥 Hand Detection (Python backend)
* **OpenCV + MediaPipe Hand Landmarker** run in a background thread (`backend/vision/camera_service.py`).
* **Normalization:** the wrist becomes the origin, coordinates are scaled by the wrist to middle-finger-base distance, and left hands are mirrored so one model serves both hands.
* **Gesture filter:** a confidence threshold, a 5-of-7 majority vote, a hold time and a cooldown that requires returning to neutral before the next action.
* Streams the annotated video as **MJPEG** and exposes the latest result over REST.

### 2. 🧠 Custom Gesture Classification (ML)
* **Self-collected dataset:** recorded with the built-in recorder across several sessions: both hands, palm and back of hand, different distances and lighting.
* **Models compared:** Random Forest, SVM and MLP, using **cross-session validation** (train on some sessions, validate on another), not random splits, because consecutive frames are near-duplicates.
* **Chosen model:** SVM (`model_v2.pkl`).
* **Swipe:** palm-centre positions over 0.6 s, resampled to 20 steps, scored by an **ensemble of 5 LSTMs** (position plus velocity) alongside a start-to-end rule.

### 3. 🎧 Spotify Integration
* **OAuth 2.0 Authorization Code flow with PKCE**, written with `requests`: `/login`, `/callback`, automatic token refresh and a git-ignored token file.
* **Mute** sets the volume to 0 and restores the previous volume, because Spotify has no mute endpoint.
* **Like** uses `PUT /me/library`, after Spotify's February 2026 API changes.

### 4. 📊 React Dashboard
* Live video with the hand skeleton, the detected gesture and its confidence, a hold-progress bar, the current track, and a gesture guide that lights up the active gesture.
* Connect / Disconnect, a floating camera window (Chrome) and an Effects toggle.
* A hidden **developer panel** records new training data.

---

## 🏗️ System Architecture

<pre>
+-----------------------------------------------------------------------------+
|                         GESTUREGROOVE PIPELINE                              |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|  Webcam  ->  OpenCV + MediaPipe Hand Landmarker  ->  21 landmarks           |
+-----------------------------------------------------------------------------+
                  |                                       |
                  v                                       v
+------------------------------------+     +-----------------------------------+
|   STATIC GESTURES                  |     |   SWIPE                           |
|   Normalize (translate/scale/      |     |   Palm centre over 0.6 s          |
|   mirror) -> SVM -> filter         |     |   Start-to-end rule + 5x LSTM     |
|   (vote + hold + cooldown)         |     |   (POST /predict_swipe)           |
+------------------------------------+     +-----------------------------------+
                  \                                       /
                   v                                     v
+-----------------------------------------------------------------------------+
|                         FastAPI  (POST /control)                            |
|        gesture -> action -> Spotify Web API (OAuth 2.0 + PKCE)              |
+-----------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|  React dashboard: live video  |  confirmed gesture  |  now playing          |
+-----------------------------------------------------------------------------+
</pre>

---

## 🔌 API Endpoints

| Endpoint | Purpose |
| :--- | :--- |
| `POST /predict` | 63 normalized landmark values -> `{gesture, confidence, metadata}` |
| `POST /predict_swipe` | 20 resampled palm positions -> `{gesture, confidence, metadata}` |
| `POST /control` | `{gesture, action?}` -> `{status, current_track}` |
| `POST /vision/start`, `POST /vision/stop` | Start or stop the Python camera |
| `GET /vision/latest` | Latest detection result (gesture, progress, event id, palm position) |
| `GET /video_feed` | MJPEG video with the hand skeleton |
| `GET /login`, `GET /callback` | Spotify OAuth |
| `GET /current`, `GET /health` | Current track and health check |

Interactive API docs: **http://127.0.0.1:8000/docs**

---

## 📈 Results

Every number comes from **held-out recording sessions** (whole sessions left out, never random frames).

### Static gestures (SVM, trained on sessions 1, 2 and 5)

| Test set | Accuracy |
| :--- | :--- |
| Session 3: palm side, both hands | **96.8%** |
| Session 6: back of hand and fists | **94.0%** |

> **What live testing taught me:** the first model (MLP, palm-only data) scored 96.6% on its test session but only about **72%** on back-of-hand and fist data, which live use exposed. I recorded targeted data and retrained. Sessions 3 and 6 were also used to check that fix, so these figures are slightly optimistic.

### Swipe

| Detector | Result |
| :--- | :--- |
| LSTM ensemble on a fresh session, scored once | **92.0%** accuracy, 95% precision, 80% recall |
| Hand-tuned rules, same session | 83.3% accuracy, 50% recall |
| LSTM ensemble, leave-one-session-out (threshold 0.75) | about 94% precision, about 82% recall |

The hand-tuned rules lost recall on a new swiping style, while the learned model generalized better.

<!-- TODO: add measured gesture-to-action delay and your live test results -->

---

## 📂 Repository Structure

<pre>
GestureGroove/
├── backend/
│   ├── main.py                  # FastAPI app and endpoints
│   ├── spotify.py               # OAuth (PKCE), token storage, playback actions
│   ├── vision/                  # Python camera pipeline
│   │   ├── camera_service.py    # OpenCV + MediaPipe + model + filter, MJPEG stream
│   │   ├── normalization.py     # Landmark normalization (translate, scale, mirror)
│   │   ├── gesture_filter.py    # Vote + hold + cooldown filter
│   │   └── test_normalization.py
│   ├── models/                  # MediaPipe hand_landmarker.task
│   ├── model_v2.pkl             # Trained SVM
│   ├── swipe_lstm_final.pt      # Trained LSTM ensemble (5 models)
│   ├── train_v2.py              # Static gesture training and evaluation
│   ├── train_swipe_final.py     # Swipe model training
│   ├── loo_swipe.py             # Swipe threshold selection (leave-one-session-out)
│   └── check_*.py               # Dataset audits
├── frontend/                    # React (Vite) dashboard
│   └── src/
│       ├── App.jsx
│       ├── swipe.js, sequence.js
│       └── components/          # TechText, SpotlightCard, ShinyText, AuroraBackground
├── data/                        # Recorded landmark and swipe datasets
├── notebooks/                   # Confusion matrices
├── docs/                        # Screenshots
└── start.sh                     # One-command launcher (Linux)
</pre>

---

## 💻 Tech Stack

| Layer | Technology | Key Responsibilities |
| :--- | :--- | :--- |
| **Frontend** | **React, Vite** | Dashboard, live video, now playing, developer recorder |
| **UI Components** | **React Bits** (TechText, SpotlightCard, ShinyText) + CSS aurora | Visual design |
| **Hand Detection** | **OpenCV, MediaPipe Hand Landmarker (Python)** | Webcam capture, 21 landmarks, annotated MJPEG stream |
| **Static Classifier** | **scikit-learn SVM** | Open palm, thumbs up, two fingers, pinch, none |
| **Swipe Detection** | **PyTorch LSTM ensemble + rule** | Motion over a 0.6 s window |
| **Backend API** | **FastAPI** | Endpoints, camera service, Spotify control |
| **Music Control** | **Spotify Web API (OAuth 2.0 + PKCE)** | Play/pause, next, previous, like, mute |

---

## ⚙️ Local Development Setup

**Requirements:** Python 3.10+ (developed on 3.14), Node.js 20+, a webcam, **Spotify Premium**, and the Spotify desktop app or web player open on the same account.

### 1. Create a Spotify app
At [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard), create an app, enable the **Web API**, and add the redirect URI `http://127.0.0.1:8000/callback`.

Then follow the steps for your operating system.


### 🐧 Linux

Project location: `~/GestureGroove` (`start.sh` expects this exact path)

**Clone**
```bash
cd ~
git clone https://github.com/Norqu1n/GestureGroove.git
cd GestureGroove
```

**Backend** (`~/GestureGroove/backend`)
```bash
cd ~/GestureGroove/backend
python3 -m venv .venv
source .venv/bin/activate        # fish: source .venv/bin/activate.fish
pip install -r requirements.txt
echo "SPOTIFY_CLIENT_ID=your_client_id" > .env
```

**Frontend** (`~/GestureGroove/frontend`)
```bash
cd ~/GestureGroove/frontend
npm install
```

**Run**
```bash
cd ~/GestureGroove
chmod +x start.sh
./start.sh
```


### 🪟 Windows (PowerShell)

Project location: `%USERPROFILE%\GestureGroove` (any folder works)

**Clone**
```powershell
cd $HOME
git clone https://github.com/Norqu1n/GestureGroove.git
cd GestureGroove
```

**Backend** (`%USERPROFILE%\GestureGroove\backend`)
```powershell
cd $HOME\GestureGroove\backend
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Set-Content -Path .env -Value "SPOTIFY_CLIENT_ID=your_client_id" -Encoding ascii
```

**Frontend** (`%USERPROFILE%\GestureGroove\frontend`)
```powershell
cd $HOME\GestureGroove\frontend
npm install
```

**Run**
```powershell
cd $HOME\GestureGroove
powershell -ExecutionPolicy Bypass -File .\start.ps1
```


### ▶️ What the launcher does
`start.sh` (Linux) and `start.ps1` (Windows) start the backend, the camera and the frontend, then open the Spotify login. Press **Ctrl+C** to stop everything.

To run the parts yourself, activate the virtual environment and run `uvicorn main:app` in `backend/`, then run `npm run dev` in `frontend/`. Visit `http://127.0.0.1:8000/login` once, then open `http://127.0.0.1:5173`.

> **Note:** The Spotify auto-launch in `/callback` assumes Linux and `/usr/bin/spotify`. On Windows, open Spotify yourself.

---

## ⚠️ Limitations

* Trained mainly on one person's hands, so other users may see lower accuracy.
* The dataset was recorded with the browser's MediaPipe, while detection now runs in Python. The Python path has not been measured separately.
* Swipe detection and Spotify firing are currently done by the web page, so it must stay open.
* Needs Spotify Premium and an active playback device. Volume control is not available on every device.
* One hand at a time.

## 🔭 Future Work

* Move swipe detection and Spotify actions fully into the backend.
* Record a fresh session through the Python pipeline for an unbiased final accuracy.
* Data from more people, and more swipe examples.
* Encrypted, multi-user token storage.

---

## 👤 Author

Built by **Sagnik Dutta** as a project for the **CSEA AI/ML Inductions**.

Credits: MediaPipe, scikit-learn, PyTorch, FastAPI, React and Vite. Some UI components are from [React Bits](https://reactbits.dev).
