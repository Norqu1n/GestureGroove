import mediapipe as mp
import cv2
import time
import joblib
from gesture_filter import GestureFilter
from pathlib import Path

from mediapipe.tasks import python
from mediapipe.tasks.python import vision

from normalization import normalize_landmarks

# Project paths
BACKEND = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND.parent

MODEL_PATH = BACKEND / "model_v2.pkl"
TASK_PATH = PROJECT_ROOT / "frontend/public/mediapipe/hand_landmarker.task"

# Load trained model
model = joblib.load(MODEL_PATH)
gesture_filter = GestureFilter()

# Initialize MediaPipe
base_options = python.BaseOptions(
    model_asset_path=str(TASK_PATH)
)

options = vision.HandLandmarkerOptions(
    base_options=base_options,
    running_mode=vision.RunningMode.VIDEO,
    num_hands=1,
    min_hand_detection_confidence=0.5,
    min_hand_presence_confidence=0.5,
    min_tracking_confidence=0.5
)

detector = vision.HandLandmarker.create_from_options(options)

# Open webcam
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

connections = vision.HandLandmarksConnections.HAND_CONNECTIONS

start_time = time.monotonic()
previous_time = start_time
frame_count = 0

try:
    while cap.isOpened():
        success, frame = cap.read()

        if not success:
            print("Unable to read webcam.")
            break

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        mp_image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=rgb
        )
        timestamp_ms = int((time.monotonic() - start_time) * 1000)

        result = detector.detect_for_video(mp_image, timestamp_ms)

        stable_gesture = "No hand"
        progress = 0.0
        fired_gesture = None

        if result.hand_landmarks:
            hand = result.hand_landmarks[0]

            handedness = (
                result.handedness[0][0].category_name
                if result.handedness else "Right"
            )

            features = normalize_landmarks(hand, handedness)

            if features is not None:
                probabilities = model.predict_proba([features])[0]

                best_index = probabilities.argmax()
                confidence = float(probabilities[best_index])

                prediction = str(model.classes_[best_index])

                if confidence < 0.75:
                    gesture = "none"
                else:
                    gesture = prediction

                # Apply gesture filter
                timestamp = time.monotonic() * 1000

                filter_result = gesture_filter.update(
                    gesture,
                    confidence,
                    timestamp
                )

                stable_gesture = filter_result["stable"]
                progress = filter_result["progress"]
                fired_gesture = filter_result["fire"]

                if fired_gesture:
                    print("GESTURE ACTION:", fired_gesture)

            # Draw hand landmarks
            for connection in connections:
                start = hand[connection.start]
                end = hand[connection.end]

                h, w, _ = frame.shape

                p1 = (int(start.x * w), int(start.y * h))
                p2 = (int(end.x * w), int(end.y * h))

                cv2.line(frame, p1, p2, (0, 255, 0), 2)

            for point in hand:
                h, w, _ = frame.shape
                x, y = int(point.x * w), int(point.y * h)
                cv2.circle(frame, (x, y), 4, (0, 0, 255), -1)
        else:
            gesture_filter.reset()
        # FPS
        frame_count += 1
        now = time.monotonic()

        if now - previous_time >= 1:
            fps = frame_count / (now - previous_time)
            previous_time = now
            frame_count = 0
        else:
            fps = 0

        cv2.putText(
            frame,
            f"Gesture: {stable_gesture}",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (0, 255, 0),
            2
        )

        cv2.putText(
            frame,
            f"Hold: {progress * 100:.0f}%",
            (20, 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 0),
            2
        )

        cv2.putText(
            frame,
            f"FPS: {fps:.1f}",
            (20, 120),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2
        )

        cv2.imshow("GestureGroove - Live Recognition", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    cap.release()
    detector.close()
    cv2.destroyAllWindows()
