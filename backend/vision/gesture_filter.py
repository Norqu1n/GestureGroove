
from collections import deque

WINDOW = 7
MIN_VOTES = 5
MIN_CONF = 0.7
HOLD_MS = 400
COOLDOWN_MS = 1200


class GestureFilter:

    def __init__(self):
        self.reset()

    def reset(self):
        self.votes = deque(maxlen=WINDOW)
        self.candidate = None
        self.candidate_since = 0
        self.last_fire = float("-inf")
        self.armed = True

    def update(self, gesture, confidence, t):

        # 1. Low-confidence predictions count as none
        vote = gesture if confidence >= MIN_CONF else "none"
        self.votes.append(vote)

        # 2. Majority voting
        counts = {}

        for prediction in self.votes:
            counts[prediction] = counts.get(prediction, 0) + 1

        top = "none"
        top_count = 0

        for prediction, count in counts.items():
            if count > top_count:
                top = prediction
                top_count = count

        stable = top if top_count >= MIN_VOTES else "none"

        # 3. None re-arms the filter
        if stable == "none":
            self.candidate = None
            self.armed = True

            return {
                "stable": stable,
                "progress": 0.0,
                "fire": None
            }

        # 4. Start hold timer for a new candidate
        if stable != self.candidate:
            self.candidate = stable
            self.candidate_since = t

        held = t - self.candidate_since
        progress = min(1.0, held / HOLD_MS)

        # 5. Fire only once after the hold and cooldown
        if (
            self.armed
            and held >= HOLD_MS
            and t - self.last_fire >= COOLDOWN_MS
        ):
            self.last_fire = t
            self.armed = False

            return {
                "stable": stable,
                "progress": 1.0,
                "fire": stable
            }

        return {
            "stable": stable,
            "progress": progress,
            "fire": None
        }
