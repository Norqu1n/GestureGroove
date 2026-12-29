FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgles2 \
    libegl1 \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements-base.txt requirements-base.txt
COPY requirements-linux.txt requirements-linux.txt
COPY requirements-dev.txt requirements-dev.txt

RUN pip install --no-cache-dir torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements-linux.txt

COPY frontend/public/mediapipe/hand_landmarker.task frontend/public/mediapipe/hand_landmarker.task
COPY backend/ backend/

WORKDIR /app/backend

CMD ["sh", "-c", "python -m uvicorn main:app --host 0.0.0.0 --port ${PORT:-10000}"]
