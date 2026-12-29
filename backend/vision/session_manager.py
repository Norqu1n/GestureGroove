
import threading
import uuid

from .frame_processor import FrameProcessor


class VisionSession:
    def __init__(self, model, user_id):
        self.user_id = user_id
        self.processor = FrameProcessor(model=model)
        self.lock = threading.Lock()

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

        self.latest_frame = None
        self.closed = False

    def process(self, frame):
        with self.lock:
            if self.closed:
                raise RuntimeError("Session is closed")

            latest, jpeg = self.processor.process_frame(frame)

            self.latest = latest
            self.latest_frame = jpeg

            return latest

    def get_latest(self):
        with self.lock:
            return self.latest.copy()

    def get_frame(self):
        with self.lock:
            return self.latest_frame

    def close(self):
        with self.lock:
            if not self.closed:
                self.closed = True
                self.processor.close()


class VisionSessionManager:
    def __init__(self, model):
        self.model = model
        self.sessions = {}
        self.lock = threading.Lock()

    def create_session(self, user_id):
        session_id = str(uuid.uuid4())
        session = VisionSession(self.model, user_id)

        with self.lock:
            self.sessions[session_id] = session

        return session_id, session

    def get_session(self, session_id, user_id):
        with self.lock:
            session = self.sessions.get(session_id)

            if session is None:
                return None

            if session.user_id != user_id:
                return None

            return session

    def remove_session(self, session_id, user_id):
        with self.lock:
            session = self.sessions.get(session_id)

            if session is None or session.user_id != user_id:
                return False

            self.sessions.pop(session_id)

        session.close()
        return True

    def close_all(self):
        with self.lock:
            sessions = list(self.sessions.values())
            self.sessions.clear()

        for session in sessions:
            session.close()
