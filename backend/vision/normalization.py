
import math


def normalize_landmarks(hand, handedness):
    """
    Convert 21 MediaPipe landmarks into 63 normalized features.

    Matches the original JavaScript normalizeLandmarks() function.

    hand: 21 MediaPipe landmark objects
    handedness: "Left" or "Right"

    Returns:
        List of 63 floats, or None if invalid.
    """

    if hand is None or len(hand) != 21:
        return None

    wrist = hand[0]
    ref = hand[9]

    # Calculate wrist-to-middle-finger-base distance.
    scale = math.hypot(
        ref.x - wrist.x,
        ref.y - wrist.y,
        ref.z - wrist.z
    )

    if scale < 1e-6:
        return None

    # Mirror left hands.
    sign = -1 if handedness == "Left" else 1

    features = []

    for point in hand:
        features.append(
            (sign * (point.x - wrist.x)) / scale
        )

        features.append(
            (point.y - wrist.y) / scale
        )

        features.append(
            (point.z - wrist.z) / scale
        )

    return features
