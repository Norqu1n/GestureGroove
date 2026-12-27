
# #!/usr/bin/env bash

# PROJECT_DIR="$HOME/GestureGroove"
# BACKEND_DIR="$PROJECT_DIR/backend"
# FRONTEND_DIR="$PROJECT_DIR/frontend"

# BACKEND_PID=""
# FRONTEND_PID=""
# CLEANED=0

# cleanup() {
#     if [ "$CLEANED" -eq 1 ]; then
#         return
#     fi
#     CLEANED=1

#     echo ""
#     echo "Stopping GestureGroove..."

#     [ -n "$BACKEND_PID" ] && kill -- "-$BACKEND_PID" 2>/dev/null
#     [ -n "$FRONTEND_PID" ] && kill -- "-$FRONTEND_PID" 2>/dev/null

#     [ -n "$BACKEND_PID" ] && wait "$BACKEND_PID" 2>/dev/null
#     [ -n "$FRONTEND_PID" ] && wait "$FRONTEND_PID" 2>/dev/null

#     echo "GestureGroove stopped."
# }

# trap cleanup EXIT INT TERM

# echo "Starting GestureGroove..."

# # Start backend without --reload
# cd "$BACKEND_DIR" || exit 1

# setsid "$BACKEND_DIR/.venv/bin/uvicorn" \
#     main:app --host 127.0.0.1 --port 8000 &

# BACKEND_PID=$!

# echo "Waiting for backend..."

# for i in {1..30}; do
#     if curl -fsS http://127.0.0.1:8000/docs >/dev/null 2>&1; then
#         break
#     fi

#     if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
#         echo "Backend failed to start."
#         exit 1
#     fi

#     sleep 1
# done

# if ! curl -fsS http://127.0.0.1:8000/docs >/dev/null 2>&1; then
#     echo "Backend startup timed out."
#     exit 1
# fi

# echo "Backend is running."
# echo "Waiting before starting webcam..."
# sleep 2

# echo "Starting webcam..."
# curl -fsS -X POST http://127.0.0.1:8000/vision/start

# echo ""
# sleep 2

# echo "Checking webcam..."
# curl -fsS http://127.0.0.1:8000/vision/latest
# echo ""
# # Start frontend

# cd "$FRONTEND_DIR" || exit 1

# setsid npm run dev -- --host 127.0.0.1 --port 5173 --strictPort &

# FRONTEND_PID=$!

# echo "Waiting for frontend..."

# for i in {1..30}; do
#     if curl -fsS http://127.0.0.1:5173 >/dev/null 2>&1; then
#         break
#     fi

#     if ! kill -0 "$FRONTEND_PID" 2>/dev/null; then
#         echo "Frontend failed to start."
#         exit 1
#     fi

#     sleep 1
# done

# if ! curl -fsS http://127.0.0.1:5173 >/dev/null 2>&1; then
#     echo "Frontend startup timed out."
#     exit 1
# fi

# echo "Frontend is running."

# # Open application and Spotify loginy
# xdg-open http://127.0.0.1:8000/login >/dev/null 2>&1 &

# echo ""
# echo "GestureGroove is ready!"
# echo "Frontend: http://127.0.0.1:5173"
# echo "Backend:  http://127.0.0.1:8000"
# echo ""
# echo "Press Ctrl+C to stop everything."
# wait


#!/usr/bin/env bash

#!/usr/bin/env bash

PROJECT_DIR="$HOME/GestureGroove"
BACKEND_DIR="$PROJECT_DIR/backend"
FRONTEND_DIR="$PROJECT_DIR/frontend"

# First-time setup: make sure a Spotify Client ID is configured.
ENV_FILE="$BACKEND_DIR/.env"
if ! grep -qE '^SPOTIFY_CLIENT_ID=[^[:space:]]+' "$ENV_FILE" 2>/dev/null \
   || grep -q 'your_client_id' "$ENV_FILE"; then
    echo ""
    echo "First-time setup: GestureGroove needs your own Spotify app."
    echo "  1. Open https://developer.spotify.com/dashboard and create an app"
    echo "  2. Tick 'Web API' and add this Redirect URI:  http://127.0.0.1:8000/callback"
    echo "  3. Open the app's Settings and copy the Client ID"
    echo ""
    read -rp "Paste your Spotify Client ID: " CLIENT_ID
    CLIENT_ID="$(echo "$CLIENT_ID" | tr -d '[:space:]')"
    if [ -z "$CLIENT_ID" ]; then
        echo "No Client ID entered."
        exit 1
    fi
    printf 'SPOTIFY_CLIENT_ID=%s\n' "$CLIENT_ID" > "$ENV_FILE"
    echo "Saved to backend/.env"
fi

BACKEND_PID=""
FRONTEND_PID=""
CLEANED=0

stop_group() {
    local pid="$1" name="$2"
    [ -n "$pid" ] || return 0

    echo "Stopping $name..."
    kill -TERM -- "-$pid" 2>/dev/null

    # Wait up to 5 seconds for every process in the group to exit
    for _ in {1..50}; do
        if ! kill -0 -- "-$pid" 2>/dev/null; then
            echo "$name stopped."
            return 0
        fi
        sleep 0.1
    done

    echo "$name did not stop, forcing it."
    kill -KILL -- "-$pid" 2>/dev/null
}

cleanup() {
    if [ "$CLEANED" -eq 1 ]; then
        return
    fi
    CLEANED=1

    # Don't let a second Ctrl+C interrupt the shutdown
    trap '' INT TERM HUP

    echo ""
    echo "Stopping GestureGroove..."

    stop_group "$FRONTEND_PID" "Frontend"
    stop_group "$BACKEND_PID" "Backend"

    echo "GestureGroove stopped."
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP    # terminal window closed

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

# Run until Ctrl+C, or until either server stops (for example the Exit button).
while kill -0 "$BACKEND_PID" 2>/dev/null && kill -0 "$FRONTEND_PID" 2>/dev/null; do
    sleep 1
done
echo "A server stopped, shutting down."