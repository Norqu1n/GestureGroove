
import cv2
from normalization import normalize_landmarks
import mediapipe as mp
import time
from pathlib import Path

# --------------------------------------------------
# 1. Locate the existing MediaPipe model
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

MODEL_PATH = (
    PROJECT_ROOT
    / "frontend"
    / "public"
    / "mediapipe"
    / "hand_landmarker.task"
)

if not MODEL_PATH.exists():
    raise FileNotFoundError(f"MediaPipe model not found: {MODEL_PATH}")


# --------------------------------------------------
# 2. Configure MediaPipe
# --------------------------------------------------

BaseOptions = mp.tasks.BaseOptions
HandLandmarker = mp.tasks.vision.HandLandmarker
HandLandmarkerOptions = mp.tasks.vision.HandLandmarkerOptions
RunningMode = mp.tasks.vision.RunningMode

options = HandLandmarkerOptions(
    base_options=BaseOptions(
        model_asset_path=str(MODEL_PATH)
    ),
    running_mode=RunningMode.VIDEO,
    num_hands=1,
    min_hand_detection_confidence=0.5,
    min_hand_presence_confidence=0.5,
    min_tracking_confidence=0.5,
)

# Connections between the 21 hand landmarks
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17)
]


# --------------------------------------------------
# 3. Start webcam and detector
# --------------------------------------------------

cap = cv2.VideoCapture(0)

if not cap.isOpened():
    raise RuntimeError("Could not open webcam")

cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

start_time = time.monotonic()
previous_frame_time = start_time

frame_count = 0
fps = 0.0

try:
    with HandLandmarker.create_from_options(options) as detector:

        while True:

            success, frame = cap.read()

            if not success:
                print("Failed to capture webcam frame")
                break

            # OpenCV uses BGR; MediaPipe expects RGB.
            rgb_frame = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2RGB
            )

            mp_image = mp.Image(
                image_format=mp.ImageFormat.SRGB,
                data=rgb_frame
            )

            # MediaPipe VIDEO mode requires increasing timestamps.
            timestamp_ms = int(
                (time.monotonic() - start_time) * 1000
            )

            result = detector.detect_for_video(
                mp_image,
                timestamp_ms
            )

            # --------------------------------------------------
            # 4. Draw detected hand landmarks
            # --------------------------------------------------

            if result.hand_landmarks:

                hand = result.hand_landmarks[0]

                handedness = "Unknown"
                features = normalize_landmarks(hand, handedness)

                if features is not None:
                    cv2.putText(
                        frame,
                        f"Features: {len(features)}",
                        (10, 145),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.7,
                        (0, 255, 0),
                        2
                    )

                if result.handedness and result.handedness[0]:
                    handedness = (
                        result.handedness[0][0].category_name
                    )

                height, width, _ = frame.shape

                points = []

                for landmark in hand:
                    x = int(landmark.x * width)
                    y = int(landmark.y * height)

                    points.append((x, y))

                    cv2.circle(
                        frame,
                        (x, y),
                        5,
                        (0, 255, 0),
                        -1
                    )

                # Draw skeleton connections
                for start, end in HAND_CONNECTIONS:
                    cv2.line(
                        frame,
                        points[start],
                        points[end],
                        (255, 100, 0),
                        2
                    )

                cv2.putText(
                    frame,
                    f"Hand: {handedness}",
                    (10, 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 255, 0),
                    2
                )

                cv2.putText(
                    frame,
                    f"Landmarks: {len(hand)}",
                    (10, 70),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 255, 0),
                    2
                )

            else:
                cv2.putText(
                    frame,
                    "No hand detected",
                    (10, 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 0, 255),
                    2
                )

            # --------------------------------------------------
            # 5. Calculate FPS
            # --------------------------------------------------

            frame_count += 1
            current_time = time.monotonic()

            if current_time - previous_frame_time >= 1.0:
                fps = frame_count / (
                    current_time - previous_frame_time
                )

                frame_count = 0
                previous_frame_time = current_time

            cv2.putText(
                frame,
                f"FPS: {fps:.1f}",
                (10, 110),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 255, 255),
                2
            )

            cv2.imshow(
                "GestureGroove - Python Hand Tracking",
                frame
            )

            # Press Q to exit
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

finally:
    cap.release()
    cv2.destroyAllWindows()
