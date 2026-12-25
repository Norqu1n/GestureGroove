import os
import base64
import time
import requests
import hashlib
import json
from pathlib import Path
import secrets
from urllib.parse import urlencode

from dotenv import load_dotenv

# Read the .env file so SPOTIFY_CLIENT_ID is available.
load_dotenv()

CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")

# Must match the Redirect URI in the Spotify dashboard EXACTLY.
REDIRECT_URI = "http://127.0.0.1:8000/callback"

# What we ask permission for (the "scopes" from Step 3.2).
SCOPES = (
    "user-modify-playback-state "
    "user-read-playback-state "
    "user-read-currently-playing "
    "user-library-modify"
)

# Spotify's login page address.
AUTH_URL = "https://accounts.spotify.com/authorize"

# Memory for pending logins: state -> code_verifier.
# In Step 3.4 the callback looks the verifier up here.
pending_logins = {}


def build_login_url():
    # 1. The code verifier: a long random secret that stays in our backend.
    #    token_urlsafe(64) makes random text that is safe inside a URL.
    verifier = secrets.token_urlsafe(64)

    # 2. The code challenge: the SHA-256 hash of the verifier.
    #    - sha256(...).digest() gives the hash as raw bytes.
    #    - urlsafe_b64encode turns the bytes into URL-safe text.
    #    - rstrip("=") removes padding characters, as PKCE requires.
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")

    # 3. The state: a random value Spotify must send back unchanged.
    #    It proves the reply belongs to the login we started (CSRF protection).
    state = secrets.token_urlsafe(16)

    # 4. Remember the verifier, filed under this state, for later.
    pending_logins[state] = verifier

    # 5. Build the full Spotify URL with all the parameters.
    params = {
        "client_id": CLIENT_ID,
        "response_type": "code",            # we want an authorization code
        "redirect_uri": REDIRECT_URI,       # where Spotify sends you back
        "scope": SCOPES,
        "code_challenge_method": "S256",    # S256 = SHA-256
        "code_challenge": challenge,        # the hash (never the verifier)
        "state": state,
    }
    return AUTH_URL + "?" + urlencode(params)

# Spotify's token address (where we swap the code for tokens).
TOKEN_URL = "https://accounts.spotify.com/api/token"

# Where we keep tokens while the server runs (memory only for now).
# "expires_at" is the clock time after which the access token is stale.
# Store Spotify tokens beside this Python file.
TOKEN_FILE = Path(__file__).resolve().parent / ".spotify_tokens.json"


def save_tokens():
    TOKEN_FILE.write_text(json.dumps(tokens))
    try:
        os.chmod(TOKEN_FILE, 0o600)
    except OSError:
        pass


def load_tokens():
    if TOKEN_FILE.exists():
        try:
            data = json.loads(TOKEN_FILE.read_text())
            return {
                "access": data.get("access"),
                "refresh": data.get("refresh"),
                "expires_at": data.get("expires_at", 0),
            }
        except (json.JSONDecodeError, OSError):
            print("Could not load saved Spotify tokens.")

    return {"access": None, "refresh": None, "expires_at": 0}


tokens = load_tokens()


def handle_callback(code, state):
    # 1. Check the state. pop() returns the verifier we stored in
    #    Step 3.3 AND removes it, so each login can be used only once.
    #    If the state is unknown, this reply isn't from a login we started.
    verifier = pending_logins.pop(state, None)
    if verifier is None:
        raise ValueError("Unknown or reused state")

    # 2. Swap the code for tokens. This is a direct server-to-server
    #    request. We send the ORIGINAL verifier here; Spotify hashes it
    #    and compares it with the challenge from /login.
    response = requests.post(
        TOKEN_URL,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT_URI,   # must match the /login one
            "client_id": CLIENT_ID,
            "code_verifier": verifier,
        },
        timeout=10,
    )
    response.raise_for_status()   # raise an error if Spotify said no
    data = response.json()

    # 3. Save the tokens.
    tokens["access"] = data["access_token"]
    tokens["refresh"] = data.get("refresh_token")
    tokens["expires_at"] = time.time() + data["expires_in"] - 30

    save_tokens()


def is_logged_in():
    return tokens["refresh"] is not None



# Base address for all Spotify Web API calls.
API = "https://api.spotify.com/v1"


def refresh_access_token():
    if not tokens["refresh"]:
        raise PermissionError("Spotify authorization required")

    response = requests.post(
        TOKEN_URL,
        data={
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh"],
            "client_id": CLIENT_ID,
        },
        timeout=10,
    )

    if response.status_code == 400:
        error = response.json().get("error")

        if error == "invalid_grant":
            tokens.update({
                "access": None,
                "refresh": None,
                "expires_at": 0,
            })
            save_tokens()
            raise PermissionError("Spotify authorization expired. Please log in again.")

    response.raise_for_status()

    data = response.json()

    tokens["access"] = data["access_token"]
    tokens["refresh"] = data.get("refresh_token", tokens["refresh"])
    tokens["expires_at"] = time.time() + data["expires_in"] - 30

    save_tokens()


def ensure_authenticated():
    """Check saved credentials and refresh the access token if needed."""
    if not is_logged_in():
        return False

    if tokens["access"] and time.time() < tokens["expires_at"]:
        return True

    try:
        refresh_access_token()
        return True

    except PermissionError:
        return False

    except requests.HTTPError as error:
        print(f"Spotify refresh failed: {error}")

        # Only discard credentials when Spotify rejects them.
        if error.response is not None and error.response.status_code in (400, 401):
            try:
                data = error.response.json()
                if data.get("error") == "invalid_grant":
                    tokens.update({
                        "access": None,
                        "refresh": None,
                        "expires_at": 0
                    })
                    save_tokens()
            except ValueError:
                pass

        return False

    except requests.RequestException as error:
        print(f"Spotify connection error: {error}")
        return False



def api_call(method, path, **kwargs):
    if not ensure_authenticated():
        raise PermissionError("Spotify login required")

    return requests.request(
        method,
        API + path,
        headers={"Authorization": "Bearer " + tokens["access"]},
        timeout=10,
        **kwargs,
    )


def get_current_track():
    response = api_call("GET", "/me/player/currently-playing")
    # 204 means "nothing is playing right now" and has no body.
    if response.status_code != 200 or not response.content:
        return None
    data = response.json()
    item = data.get("item")
    if not item:
        return None
    return {
        "name": item["name"],
        "artist": ", ".join(a["name"] for a in item["artists"]),
        "is_playing": data.get("is_playing", False),
    }


def play_pause():
    # Look up the current state first, then do the opposite.
    track = get_current_track()
    if track and track["is_playing"]:
        return api_call("PUT", "/me/player/pause")
    return api_call("PUT", "/me/player/play")

    # Saved volume, so a second pinch can restore it after muting.
saved_volume = 50


def next_track():
    return api_call("POST", "/me/player/next")


def previous_track():
    return api_call("POST", "/me/player/previous")


def toggle_mute():
    # Spotify has no mute endpoint: we set volume to 0, then restore it.
    global saved_volume
    response = api_call("GET", "/me/player")
    if response.status_code != 200 or not response.content:
        return None                      # no active device
    device = response.json().get("device") or {}
    volume = device.get("volume_percent")
    if volume is None:
        return None                      # device doesn't support volume
    if volume > 0:
        saved_volume = volume            # remember it, then mute
        return api_call("PUT", "/me/player/volume", params={"volume_percent": 0})
    return api_call("PUT", "/me/player/volume",
                    params={"volume_percent": saved_volume or 50})


def like_current():
    # Save the playing track to Liked Songs.
    response = api_call("GET", "/me/player/currently-playing")
    if response.status_code != 200 or not response.content:
        return None
    item = response.json().get("item")
    if not item:
        return None
    # Spotify has been changing its library endpoints, so if this returns
    # 403 or 404, we check the current docs together.
        # Spotify's Feb 2026 API: save by URI via /me/library.
    return api_call("PUT", "/me/library", params={"uris": "spotify:track:" + item["id"]})

