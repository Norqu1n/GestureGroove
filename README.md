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

> ▶️ **[Watch the demo video](https://github.com/user-attachments/assets/3934f54f-954c-4ed7-a61f-66809af08192)**

---

</div>

## 📌 Problem & Overview

Controlling music usually means reaching for a phone or keyboard. **GestureGroove** lets you play, pause, skip, like and mute Spotify with hand gestures shown to a webcam.

A MediaPipe hand landmarker extracts 21 landmarks per frame. They are normalized and classified by a model trained on a **gesture dataset I collected myself**. Swipe is *motion*, which a single-frame classifier cannot see, so it has its own detector: an **LSTM ensemble** wrapped in safety checks. A filter turns the noisy per-frame predictions into rare, deliberate actions, which are sent to Spotify through OAuth-authenticated Web API calls.

---
## ✋ Gesture Controls

| Gesture | Action | Detected by |
| :--- | :--- | :--- |
| ✋ **Open palm** | Play / Pause | SVM classifier |
| 👍 **Thumbs up** | Like song | SVM classifier |
| ✌️ **Two fingers** | Next track | SVM classifier |
| 👈 **Swipe left** | Previous track | LSTM ensemble + safety checks |
| 🤏 **Pinch** | Mute / Unmute | SVM classifier |

A sixth class, `none` (fists, relaxed hands, half-formed gestures), exists so an idle hand never triggers anything.

---

## 🚀 Core Modules

### 1. 🎥 Hand Detection (Python backend)
* **OpenCV + MediaPipe Hand Landmarker** run in a background thread (`backend/vision/camera_service.py`).
* **Normalization:** the wrist becomes the origin, coordinates are scaled by the wrist to middle-finger-base distance, and left hands are mirrored so one model serves both hands.
* **Gesture filter:** a confidence threshold, a 5-of-7 majority vote, a hold time (default 700 ms, set in `gesture_filter.py`) and a cooldown that requires returning to neutral before the next action.
* Streams the annotated video as **MJPEG** and exposes the latest result over REST.

### 2. 🧠 Custom Gesture Classification (ML)
* **Self-collected dataset:** recorded with the built-in recorder across several sessions: both hands, palm and back of hand, different distances and lighting.
* **Models compared:** Random Forest, SVM and MLP, using **cross-session validation** (train on some sessions, validate on another), not random splits, because consecutive frames are near-duplicates.
* **Chosen model:** SVM (`model_v2.pkl`).
* **Swipe:** palm-centre positions over 0.6 s, resampled to 20 steps and scored by an **ensemble of 5 LSTMs** (position plus velocity). Safety checks sit around the model, because a per-window false-positive rate that looks small offline becomes frequent accidental triggers when checked many times a second:
  * the hand must have been tracked continuously for about 0.8 s,
  * it must move left by at least 12% of the frame width, away from the frame edges,
  * a jump in tracking or a gap longer than 0.2 s clears the history,
  * the LSTM must be confident (0.85 or more) on **two consecutive windows**,
  * a cooldown and a short mute of static gestures follow each swipe, so an open-hand swipe cannot also pause the music.


### 3. 🎧 Spotify Integration (In Progress)
> **🚧 Project Status**
> 
> **THE LOCAL INTEGRATION OF THIS PROJECT AS GIVEN STEPS IN THE MAIN BRANCH STILL WORKS PROPERLY**
> 
> **The frontend and multi-user functionality are working successfully. Spotify integration is currently in progress and is being worked on.**
>
> The core gesture recognition pipeline, webcam access, dashboard and backend deployment are operational. Spotify connectivity and music control are the remaining integration work.

* **OAuth 2.0 Authorization Code flow with PKCE**, written with `requests`: `/login`, `/callback`, automatic token refresh and a git-ignored token file, so you log in once.
* **Mute** sets the volume to 0 and restores the previous volume, because Spotify has no mute endpoint.
* **Like** uses `PUT /me/library`, after Spotify's February 2026 API changes.

### 4. 📊 React Dashboard
* Live video with the hand skeleton, the detected gesture and its confidence, a hold-progress bar, the current track, and a gesture guide that lights up the active gesture.
* Connect / Disconnect, a floating camera window (Chrome) and an Effects toggle.
* An **Exit** button (top right) that stops the camera and both servers and closes the page.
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
|   mirror) -> SVM -> filter         |     |   Safety checks -> 5x LSTM        |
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
| `POST /shutdown` | Stops the camera and the backend (local requests from the dashboard only) |
| `GET /login`, `GET /callback` | Spotify OAuth |
| `GET /current`, `GET /health` | Current track, and a health check that also reports whether a Client ID is configured |

Interactive API docs: **http://127.0.0.1:8000/docs**

`/shutdown` is guarded because stopping the app is dangerous: it accepts only loopback clients, only the dashboard's origin, and a custom header that forces a CORS preflight, so another website cannot trigger it.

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

> **Offline vs live:** these figures are per pre-cut window. Live, the model is asked about overlapping windows many times a second, so even a small false-positive rate produced accidental "previous track" actions. That is why the live detector adds tracking, direction, edge and two-in-a-row checks, which trade some recall for fewer false triggers.

<!-- TODO: add measured gesture-to-action delay and your live test results -->

---

## 📂 Repository Structure

<pre>
GestureGroove/
├── backend/
│   ├── main.py                    # FastAPI app and endpoints
│   ├── spotify.py                 # OAuth (PKCE), token storage, playback actions
│   ├── vision/                    # Python camera pipeline
│   │   ├── camera_service.py      # OpenCV + MediaPipe + model + filter, MJPEG stream
│   │   ├── normalization.py       # Landmark normalization (translate, scale, mirror)
│   │   ├── gesture_filter.py      # Vote + hold + cooldown filter
│   │   └── test_normalization.py
│   ├── models/                    # MediaPipe hand_landmarker.task
│   ├── model_v2.pkl               # Trained SVM
│   ├── swipe_lstm_final.pt        # Trained LSTM ensemble (5 models)
│   ├── swipe_config_final.json    # Swipe threshold
│   ├── train_v2.py                # Static gesture training and evaluation
│   ├── train_swipe_final.py       # Swipe model training
│   ├── loo_swipe.py               # Swipe threshold selection (leave-one-session-out)
│   ├── check_*.py                 # Dataset audits
│   ├── requirements-base.txt      # Shared dependencies
│   ├── requirements-linux.txt     # Linux install (base + torch)
│   ├── requirements-windows.txt   # Windows install (base + torch)
│   ├── requirements-dev.txt       # Training and data scripts (pandas, matplotlib)
│   └── .env.example               # Template for the Spotify Client ID
├── frontend/                      # React (Vite) dashboard
│   └── src/
│       ├── App.jsx
│       ├── lstmSwipe.js           # LSTM swipe detector with safety checks
│       ├── sequence.js            # Window resampling for swipe data
│       └── components/            # TechText, SpotlightCard, ShinyText, AuroraBackground
├── data/                          # Recorded landmark and swipe datasets
├── notebooks/                     # Confusion matrices
├── docs/                          # Screenshots
├── start.sh                       # One-command launcher (Linux)
├── start.ps1, start.bat           # One-command launcher (Windows)
</pre>

---

## 💻 Tech Stack

| Layer | Technology | Key Responsibilities |
| :--- | :--- | :--- |
| **Frontend** | **React, Vite** | Dashboard, live video, now playing, developer recorder |
| **UI Components** | **React Bits** (TechText, SpotlightCard, ShinyText) + CSS aurora | Visual design |
| **Hand Detection** | **OpenCV, MediaPipe Hand Landmarker (Python)** | Webcam capture, 21 landmarks, annotated MJPEG stream |
| **Static Classifier** | **scikit-learn SVM** | Open palm, thumbs up, two fingers, pinch, none |
| **Swipe Detection** | **PyTorch LSTM ensemble + safety checks** | Motion over a 0.6 s window |
| **Backend API** | **FastAPI** | Endpoints, camera service, Spotify control |
| **Music Control** | **Spotify Web API (OAuth 2.0 + PKCE)** | Play/pause, next, previous, like, mute |

---

## ⚙️ Local Development Setup

**Requirements:** Python 3.10+ (developed on 3.14), Node.js 20+, a webcam, and a Spotify account. **Playback control (play/pause, next, previous, mute) needs Spotify Premium**, because Spotify's Web API does not allow those calls for free accounts. Keep the Spotify desktop app or web player open on the same account so there is an active device.

### 1. Create your own Spotify app (2 minutes)

GestureGroove does **not** ship with a Spotify Client ID. Each user creates their own, because Spotify apps in development mode only allow the accounts added to them.

1. Go to [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) and **Create app**.
2. Tick **Web API** and add the Redirect URI `http://127.0.0.1:8000/callback`.
3. Open the app's **Settings** and copy the **Client ID** (not the secret; none is needed).

The launcher asks for the Client ID the **first time** and saves it to `backend/.env`. To set it by hand instead, copy `backend/.env.example` to `backend/.env` and put your Client ID in it. You log in to Spotify once; the tokens are saved locally and reused.

Then follow the steps for your operating system.

### 🐧 Linux

Project location: `~/GestureGroove` (`start.sh` expects this exact path)

```bash
# Clone
cd ~
git clone https://github.com/Norqu1n/GestureGroove.git
cd GestureGroove

# Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate        # fish: source .venv/bin/activate.fish
pip install torch --index-url https://download.pytorch.org/whl/cpu   # optional: CPU build, avoids a multi-GB CUDA download
pip install -r requirements-linux.txt

# Frontend
cd ../frontend
npm install

# Run
cd ..
chmod +x start.sh
./start.sh
```

### 🪟 Windows (PowerShell)

Project location: any folder

```powershell
# Clone
cd $HOME
git clone https://github.com/Norqu1n/GestureGroove.git
cd GestureGroove

# Backend
cd backend
.venv\Scripts\activate
*(Note: If you installed Python via the Microsoft Store or Conda, use python -m venv .venv instead.)*
.\.venv\Scripts\Activate.ps1
pip install -r requirements-windows.txt

# Frontend
cd ..\frontend
npm install

# Run
cd ..
.\start.bat
```

If PowerShell blocks `Activate.ps1`, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first. `start.bat` already bypasses the policy for the launcher itself.

For training and the data-check scripts, also run `pip install -r requirements-dev.txt`.

### ▶️ What the launcher does
`start.sh` (Linux) and `start.bat` / `start.ps1` (Windows) start the backend, the camera and the frontend, then open the Spotify login. Stop everything with **Ctrl+C**, or with the **Exit** button in the dashboard.

To run the parts yourself, activate the virtual environment and run `uvicorn main:app` in `backend/`, then run `npm run dev` in `frontend/`. Visit `http://127.0.0.1:8000/login` once, then open `http://127.0.0.1:5173`.

> After login the backend tries to open the Spotify desktop app. This is best-effort and depends on how Spotify is installed; if it does not open, start Spotify yourself.

---

## 📈 Scalability & System Design

GestureGroove currently runs as a **single-user local app**. This section records where it would break at scale and how I would fix it, using lessons from how Spotify designs its own systems.

### Lessons taken from Spotify's system design

Spotify runs several hundred microservices, mostly on Kubernetes in Google Cloud, and each service owns the data store that suits its access pattern. Its event pipeline (plays, skips, searches) reached a peak above 8 million events per second and over 350 TB of raw data a day (figures reported in 2019). Ideas from it that apply directly to this project:

| Spotify idea | How it applies to GestureGroove |
| :--- | :--- |
| Producers and consumers are decoupled by an event pipeline | A queue between "gesture confirmed" and "call Spotify", so a slow or rate-limited Spotify call can never stall the camera loop |
| Each event type gets its own topic, so one blocked type does not stop the others | Separate streams for gesture events and playback-state updates |
| Each service owns its data store, chosen for its access pattern | Tokens in an encrypted database, short-lived state in Redis, gesture logs append-only, models versioned in object storage |
| Moved from self-managed Kafka to a managed service to cut operational load | Use managed Postgres and Redis instead of running my own |
| Small, independently deployable services | Vision, inference and Spotify control are already separate modules (`vision/`, `main.py`, `spotify.py`), so they can become separate services later. I deliberately stay a modular monolith until load requires more |

Spotify's **Web API** rules also shape the design, because every playback action goes through it:

* Requests that are sent too fast get HTTP 429 with a `Retry-After` header. Retries should be few (3 to 5) and respect that header.
* A *quota* error is different from a rate limit: it must not be retried automatically.
* Apps in development mode have tighter limits, and apps meant for many simultaneous users should apply for **extended quota mode**.
* One batch request counts once toward the limit, and rarely-changing data should be cached.

### What exists today

| Component | Scales? | Notes |
| :--- | :--- | :--- |
| `POST /predict`, `POST /predict_swipe` | ✅ Stateless | Each call only reads the loaded model, so API workers can be copied behind a load balancer. Measured model latency is a few milliseconds |
| Model files | ✅ Read-only | Can be shared across workers |
| OAuth with PKCE | ⚠️ Single user | Pending logins and tokens are module-level state, and tokens are stored in one local file |
| Camera service | ❌ Single user | Opens the **server's** webcam, so it supports exactly one camera |
| `/vision/latest` polling | ⚠️ Chatty | The page polls about 25 times a second |
| `/current` polling | ⚠️ Spotify-bound | Every open page polls Spotify every few seconds |
| Spotify calls | ⚠️ No back-off yet | A 429 currently becomes a lost gesture |

### Target architecture (planned)

<pre>
USER'S DEVICE                           CLOUD (stateless, scaled horizontally)
+---------------------------+           +--------------------------------------------+
| Webcam                    |           |  Load balancer                             |
| MediaPipe + classifier    |  confirmed|     |                                      |
| + filter + swipe          |  gesture  |  API workers (FastAPI, N copies)           |
| (browser or local agent)  | --------> |     |                                      |
+---------------------------+  events   |  Queue (Redis Streams): gesture events     |
        ^                     only      |     |                                      |
        | now-playing (push)            |  Spotify workers: per-user rate limit,     |
        +-------------------------------+     backoff on 429, shared track cache     |
                                        |     |                                      |
                                        |  Postgres: users + encrypted tokens        |
                                        |  Object storage: versioned models          |
                                        |  Metrics, logs                             |
                                        +--------------------------------------------+
</pre>

**Why edge detection matters most:** my first version ran MediaPipe in the browser, so the server received 63 numbers per frame. Moving detection to Python fixed background operation but means the server needs each user's camera. At scale, detection should run on the user's device and send only *confirmed gesture events*, which is roughly one small message every few seconds per user. At that point the limiting factor is **Spotify's API quota**, not my CPU. As a rough estimate, one core handling a few-millisecond prediction serves only a few dozen users at 15 predictions a second, but thousands of users if it only receives confirmed events.

### Roadmap, by impact and effort

| # | Change | Impact | Effort | Status |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Back off on HTTP 429 using `Retry-After`; never retry quota errors | High | Low | Planned |
| 2 | Cache the now-playing track for a few seconds | Medium | Low | Planned |
| 3 | Metrics per stage: latency, gestures fired, 429 count | Medium | Low | Planned |
| 4 | Replace polling with WebSocket or Server-Sent Events | Medium | Medium | Planned |
| 5 | Per-user sessions and encrypted token storage in a database | High | Medium | Planned |
| 6 | Queue between gesture events and Spotify calls, with per-user rate limiting | High | Medium | Planned |
| 7 | Edge detection (browser or local agent), server receives events only | Very high | Medium to high | Planned |
| 8 | Apply for Spotify extended quota mode | Required for many users | Process | Planned |
| 9 | Model registry and versioning, per-user calibration | Medium | High | Planned |

### Trade-offs I chose on purpose

* **Modular monolith first, microservices later.** Splitting services early would add network calls and deployment work to a project with one user. The module boundaries are already where the service boundaries would go.
* **Held-out evaluation over scale features.** The time went into measuring accuracy honestly (session-based splits, a fresh test session) rather than infrastructure that a single-user demo cannot exercise.

---

## ⚠️ Limitations

* **Spotify Premium is needed for playback control** (play/pause, next, previous, mute) and an active playback device is required. Gesture recognition and the dashboard work without it. Volume control is not available on every device.
* **Every user needs their own Spotify app** (Client ID), because apps in development mode only allow listed accounts.
* Trained mainly on one person's hands, so other users may see lower accuracy.
* The dataset was recorded with the browser's MediaPipe, while detection now runs in Python. The Python path has not been measured separately.
* The **Exit** button closes the tab only if the browser allows scripts to close it; otherwise it shows a "stopped" screen. The servers always stop.
* One hand at a time.

### Sources

* Spotify Engineering: [Event Delivery, the Road to the Cloud](https://engineering.atspotify.com/2016/2/spotifys-event-delivery-the-road-to-the-cloud-part-i)
* InfoQ: [Experience Running Spotify's Event Delivery System in the Cloud](https://www.infoq.com/news/2019/12/spotify-event-delivery)
* Spotify for Developers: [Rate Limits](https://developer.spotify.com/documentation/web-api/concepts/rate-limits) and [Quota Modes](https://developer.spotify.com/documentation/web-api/concepts/quota-modes)

## 👤 Author

Built by **Sagnik Dutta** as a project for the **CSEA AI/ML Inductions**.

Credits: MediaPipe, scikit-learn, PyTorch, FastAPI, React and Vite. Some UI components are from [React Bits](https://reactbits.dev).
