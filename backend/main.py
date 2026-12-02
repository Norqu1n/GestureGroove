from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse

import spotify

app = FastAPI()


@app.get("/health")
def health():
    # Now also reports whether Spotify is connected.
    return {"status": "ok", "spotify_logged_in": spotify.is_logged_in()}


@app.get("/login")
def login():
    return RedirectResponse(spotify.build_login_url())


@app.get("/callback")
def callback(code: str = None, state: str = None, error: str = None):
    # If you clicked "Cancel" on Spotify's page, it returns ?error=...
    if error or not code or not state:
        raise HTTPException(status_code=400, detail=f"Login failed: {error}")
    try:
        spotify.handle_callback(code, state)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"message": "Spotify connected. You can close this tab."}