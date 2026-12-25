
#!/usr/bin/env bash

PROJECT_DIR="$HOME/GestureGroove"
BACKEND_DIR="$PROJECT_DIR/backend"
FRONTEND_DIR="$PROJECT_DIR/frontend"

BACKEND_PID=""
FRONTEND_PID=""
CLEANED=0

cleanup() {
    if [ "$CLEANED" -eq 1 ]; then
        return
    fi
    CLEANED=1

    echo ""
    echo "Stopping GestureGroove..."

    [ -n "$BACKEND_PID" ] && kill -- "-$BACKEND_PID" 2>/dev/null
    [ -n "$FRONTEND_PID" ] && kill -- "-$FRONTEND_PID" 2>/dev/null

    [ -n "$BACKEND_PID" ] && wait "$BACKEND_PID" 2>/dev/null
    [ -n "$FRONTEND_PID" ] && wait "$FRONTEND_PID" 2>/dev/null

    echo "GestureGroove stopped."
}

trap cleanup EXIT INT TERM

echo "Starting GestureGroove..."

# Start backend without --reload
cd "$BACKEND_DIR" || exit 1

setsid "$BACKEND_DIR/.venv/bin/uvicorn" \
    main:app --host 127.0.0.1 --port 8000 &

BACKEND_PID=$!

echo "Waiting for backend..."

for i in {1..30}; do
    if curl -fsS http://127.0.0.1:8000/docs >/dev/null 2>&1; then
        break
    fi

    if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
        echo "Backend failed to start."
        exit 1
    fi

    sleep 1
done

if ! curl -fsS http://127.0.0.1:8000/docs >/dev/null 2>&1; then
    echo "Backend startup timed out."
    exit 1
fi

echo "Backend is running."
echo "Waiting before starting webcam..."
sleep 2

echo "Starting webcam..."
curl -fsS -X POST http://127.0.0.1:8000/vision/start

echo ""
sleep 2

echo "Checking webcam..."
curl -fsS http://127.0.0.1:8000/vision/latest
echo ""
# Start frontend

cd "$FRONTEND_DIR" || exit 1

setsid npm run dev -- --host 127.0.0.1 --port 5173 --strictPort &

FRONTEND_PID=$!

echo "Waiting for frontend..."

for i in {1..30}; do
    if curl -fsS http://127.0.0.1:5173 >/dev/null 2>&1; then
        break
    fi

    if ! kill -0 "$FRONTEND_PID" 2>/dev/null; then
        echo "Frontend failed to start."
        exit 1
    fi

    sleep 1
done

if ! curl -fsS http://127.0.0.1:5173 >/dev/null 2>&1; then
    echo "Frontend startup timed out."
    exit 1
fi

echo "Frontend is running."

# Open application and Spotify login
xdg-open http://127.0.0.1:8000/login >/dev/null 2>&1 &

echo ""
echo "GestureGroove is ready!"
echo "Frontend: http://127.0.0.1:5173"
echo "Backend:  http://127.0.0.1:8000"
echo ""
echo "Press Ctrl+C to stop everything."
wait
