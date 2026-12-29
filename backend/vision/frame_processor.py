
import cv2
import time
import joblib
import mediapipe as mp

from pathlib import Path
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

from .normalization import normalize_landmarks
from .gesture_filter import GestureFilter


BACKEND = Path(__file__).resolve().parents[1]
TASK_PATH = (
    BACKEND.parent
    / "frontend"
    / "public"
    / "mediapipe"
    / "hand_landmarker.task"
)
MODEL_PATH = BACKEND / "model_v2.pkl"


class FrameProcessor:
    """
    Processes frames supplied by one browser webcam session.

    Each visitor must have their own FrameProcessor instance.
    The trained SVM model can optionally be shared between instances.
    """

    def __init__(self, model=None):
        self.model = model if model is not None else joblib.load(MODEL_PATH)

        self.gesture_filter = GestureFilter()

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

        self.detector = vision.HandLandmarker.create_from_options(
            options
        )

        self.connections = (
            vision.HandLandmarksConnections.HAND_CONNECTIONS
        )

        self.start_time = time.monotonic()
        self.previous_time = self.start_time
        self.frame_count = 0
        self.fps = 0.0

        self.last_timestamp_ms = -1
        self.event_id = 0
        self.last_fired = None
        self.closed = False

    def process_frame(self, frame):
        """
        Input:
            frame: OpenCV BGR image supplied by the browser.

        Returns:
            (latest_prediction, annotated_jpeg_bytes)
        """

        if self.closed:
            raise RuntimeError("FrameProcessor is closed")

        if frame is None or frame.size == 0:
            raise ValueError("Invalid webcam frame")

        frame = frame.copy()

        timestamp_ms = int(
            (time.monotonic() - self.start_time) * 1000
        )

        # MediaPipe VIDEO timestamps must increase.
        timestamp_ms = max(
            timestamp_ms,
            self.last_timestamp_ms + 1
        )
        self.last_timestamp_ms = timestamp_ms

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        mp_image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=rgb
        )

        result = self.detector.detect_for_video(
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

                raw_gesture = str(
                    self.model.classes_[best_index]
                )

                filter_result = self.gesture_filter.update(
                    raw_gesture,
                    confidence,
                    time.monotonic() * 1000
                )

                stable_gesture = filter_result["stable"]
                progress = filter_result["progress"]
                fired = filter_result["fire"]

            # Palm centre for swipe detection in React.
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

            h, w, _ = frame.shape

            # Draw hand connections.
            for connection in self.connections:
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

            # Draw landmarks.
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

        # FPS calculation.
        self.frame_count += 1
        now = time.monotonic()

        if now - self.previous_time >= 1:
            self.fps = (
                self.frame_count / (now - self.previous_time)
            )
            self.previous_time = now
            self.frame_count = 0

        if fired:
            self.event_id += 1
            self.last_fired = fired

        latest = {
            "hand_detected": hand_detected,
            "raw_gesture": raw_gesture,
            "gesture": stable_gesture,
            "confidence": confidence,
            "progress": progress,
            "fired": self.last_fired,
            "event_id": self.event_id,
            "fps": round(self.fps, 1),
            "features": (
                list(features)
                if features is not None else None
            ),
            "palm": palm,
            "timestamp_ms": timestamp_ms,
            "handedness": handedness,
            "error": None
        }

        # Draw status on the frame.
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
            f"FPS: {self.fps:.1f}",
            (20, 145),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (255, 255, 255),
            2
        )

        success, buffer = cv2.imencode(
            ".jpg",
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, 80]
        )

        if not success:
            raise RuntimeError("Could not encode processed frame")

        return latest, buffer.tobytes()

    def close(self):
        if not self.closed:
            self.closed = True
            self.detector.close()
