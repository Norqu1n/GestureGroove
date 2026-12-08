import os
import base64
import time
import requests
import hashlib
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
tokens = {"access": None, "refresh": None, "expires_at": 0}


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
    tokens["refresh"] = data["refresh_token"]
    # expires_in is seconds (about 3600). We subtract 30 as a safety margin.
    tokens["expires_at"] = time.time() + data["expires_in"] - 30


def is_logged_in():
    return tokens["refresh"] is not None



# Base address for all Spotify Web API calls.
API = "https://api.spotify.com/v1"


def refresh_access_token():
    # The access token lasts about 1 hour. The refresh token gets a new
    # one without asking you to log in again.
    response = requests.post(
        TOKEN_URL,
        data={
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh"],
            "client_id": CLIENT_ID,
        },
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()
    tokens["access"] = data["access_token"]
    # Spotify only sometimes sends a new refresh token, so keep the old one otherwise.
    tokens["refresh"] = data.get("refresh_token", tokens["refresh"])
    tokens["expires_at"] = time.time() + data["expires_in"] - 30


def api_call(method, path, **kwargs):
    # One helper for every Spotify request, so the token logic lives in one place.
    if not is_logged_in():
        raise PermissionError("Not logged in")
    if time.time() >= tokens["expires_at"]:
        refresh_access_token()   # token is stale, get a fresh one first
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

