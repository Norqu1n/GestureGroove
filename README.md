# GestureGroove

**AI gesture-controlled Spotify, using MediaPipe and a custom-trained ML model.**

GestureGroove lets you control your music without touching your phone or
keyboard. It watches your hand through a webcam, recognizes custom gestures
in real time, and turns them into Spotify playback controls.

## How it works

1. **Hand detection:** MediaPipe detects the hand in the webcam feed and
   extracts 21 landmarks.
2. **Normalization:** Landmark coordinates are normalized so the result does
   not depend on where the hand is or how far it is from the camera.
3. **Gesture classification:** A classifier trained on a gesture dataset I
   collected myself (Random Forest / SVM / MLP) predicts the gesture.
4. **Spotify control:** The recognized gesture is mapped to an action through
   the Spotify Web API, authenticated with OAuth.

## Gesture controls

| Gesture | Action |
|---|---|
| Open palm | Play / Pause |
| Thumbs up | Like song |
| Two fingers | Next track |
| Swipe left | Previous track |
| Pinch | Mute / Unmute (where supported) |

## Tech stack

- **Frontend:** React (Vite), webcam feed, gesture display, now-playing info
- **Hand tracking:** MediaPipe Hand Landmarker
- **Backend:** Python, FastAPI (`POST /predict`, `POST /control`)
- **ML:** scikit-learn
- **Integration:** Spotify Web API with OAuth

## Status

In development. Deadline: 27 December 2026.