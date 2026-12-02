import os
import base64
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