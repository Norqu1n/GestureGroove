
import cv2
import time
import joblib
import threading
import mediapipe as mp

from pathlib import Path
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

from .normalization import normalize_landmarks
from .gesture_filter import GestureFilter


BACKEND = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND.parent

MODEL_PATH = BACKEND / "model_v2.pkl"
TASK_PATH = PROJECT_ROOT / "frontend/public/mediapipe/hand_landmarker.task"


class CameraService:

    def __init__(self):
        self.model = joblib.load(MODEL_PATH)
        self.gesture_filter = GestureFilter()

        self.lock = threading.Lock()
        self.latest_frame = None
        self.thread = None
        self.running = False

        self.event_id = 0
        self.last_fired = None

        self.latest = {
            "hand_detected": False,
            "raw_gesture": "none",
            "gesture": "none",
            "confidence": 0.0,
            "progress": 0.0,
            "fired": None,
            "event_id": 0,
            "fps": 0.0,
            "features": None,
            "palm": None,
            "timestamp_ms": 0,
            "handedness": None,
            "error": None
        }

    def start(self):
        if self.running:
            return

        self.running = True
        self.thread = threading.Thread(
            target=self._camera_loop,
            daemon=True
        )
        self.thread.start()

    def stop(self):
        self.running = False

        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=3)

    def get_latest(self):
        with self.lock:
            return self.latest.copy()

    def get_frame(self):
        with self.lock:
            return self.latest_frame
        
    def _camera_loop(self):

        cap = cv2.VideoCapture(0)

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        if not cap.isOpened():
            with self.lock:
                self.latest["error"] = "Cannot open webcam"
            self.running = False
            cap.release()
            return

        detector = None

        try:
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

            detector = vision.HandLandmarker.create_from_options(
                options
            )

            connections = vision.HandLandmarksConnections.HAND_CONNECTIONS

            start_time = time.monotonic()
            previous_time = start_time
            frame_count = 0
            fps = 0.0

            while self.running:

                success, frame = cap.read()

                if not success:
                    time.sleep(0.01)
                    continue

                timestamp_ms = int(
                    (time.monotonic() - start_time) * 1000
                )

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

                mp_image = mp.Image(
                    image_format=mp.ImageFormat.SRGB,
                    data=rgb
                )

                result = detector.detect_for_video(
                    mp_image,
                    timestamp_ms
                )

                raw_gesture = "none"
                stable_gesture = "none"
                confidence = 0.0
                progress = 0.0
                fired = None
                hand_detected = False
                features = None
                palm = None
                handedness = None

                if result.hand_landmarks:

                    hand_detected = True
                    hand = result.hand_landmarks[0]

                    handedness = (
                        result.handedness[0][0].category_name
                        if result.handedness else "Right"
                    )

                    features = normalize_landmarks(
                        hand,
                        handedness
                    )

                    if features is not None:

                        probabilities = self.model.predict_proba(
                            [features]
                        )[0]

                        best_index = probabilities.argmax()
                        confidence = float(probabilities[best_index])

                        prediction = str(
                            self.model.classes_[best_index]
                        )

                        raw_gesture = (
                            prediction
                            if confidence >= 0.75
                            else "none"
                        )

                        filter_result = self.gesture_filter.update(
                            raw_gesture,
                            confidence,
                            time.monotonic() * 1000
                        )

                        stable_gesture = filter_result["stable"]
                        progress = filter_result["progress"]
                        fired = filter_result["fire"]

                    # Palm centre for swipe recording
                    palm_indices = [0, 5, 9, 13, 17]

                    palm_x = sum(
                        hand[i].x for i in palm_indices
                    ) / 5

                    palm_y = sum(
                        hand[i].y for i in palm_indices
                    ) / 5

                    palm = {
                        "x": float(palm_x),
                        "y": float(palm_y)
                    }

                    # Draw connections
                    h, w, _ = frame.shape

                    for connection in connections:
                        start_point = hand[connection.start]
                        end_point = hand[connection.end]

                        p1 = (
                            int(start_point.x * w),
                            int(start_point.y * h)
                        )

                        p2 = (
                            int(end_point.x * w),
                            int(end_point.y * h)
                        )

                        cv2.line(
                            frame, p1, p2,
                            (0, 255, 0), 2
                        )

                    # Draw landmarks
                    for point in hand:
                        x = int(point.x * w)
                        y = int(point.y * h)

                        cv2.circle(
                            frame,
                            (x, y),
                            4,
                            (0, 0, 255),
                            -1
                        )

                else:
                    self.gesture_filter.reset()

                # FPS calculation
                frame_count += 1
                now = time.monotonic()

                if now - previous_time >= 1:
                    fps = frame_count / (now - previous_time)
                    previous_time = now
                    frame_count = 0

                # Keep the latest fired event and its ID
                with self.lock:

                    if fired:
                        self.event_id += 1
                        self.last_fired = fired

                    self.latest = {
                        "hand_detected": hand_detected,
                        "raw_gesture": raw_gesture,
                        "gesture": stable_gesture,
                        "confidence": confidence,
                        "progress": progress,
                        "fired": self.last_fired,
                        "event_id": self.event_id,
                        "fps": round(fps, 1),
                        "features": (
                            list(features)
                            if features is not None else None
                        ),
                        "palm": palm,
                        "timestamp_ms": timestamp_ms,
                        "handedness": handedness,
                        "error": None
                    }

                # Native OpenCV window
                cv2.putText(
                    frame,
                    f"Gesture: {stable_gesture}",
                    (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 255, 0),
                    2
                )

                cv2.putText(
                    frame,
                    f"Confidence: {confidence:.2%}",
                    (20, 75),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (255, 255, 0),
                    2
                )

                cv2.putText(
                    frame,
                    f"Hold: {progress * 100:.0f}%",
                    (20, 110),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (255, 255, 0),
                    2
                )

                cv2.putText(
                    frame,
                    f"FPS: {fps:.1f}",
                    (20, 145),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (255, 255, 255),
                    2
                )

                # Encode processed frame for React frontend
                success, buffer = cv2.imencode(
                    ".jpg",
                    frame,
                    [cv2.IMWRITE_JPEG_QUALITY, 80]
                )

                if success:
                    with self.lock:
                        self.latest_frame = buffer.tobytes()


        except Exception as error:
            with self.lock:
                self.latest["error"] = str(error)

        finally:
            cap.release()

            if detector is not None:
                detector.close()

            cv2.destroyAllWindows()
            self.running = False
