from fastapi import FastAPI
from fastapi.responses import RedirectResponse

import spotify

app = FastAPI()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/login")
def login():
    # Build the Spotify URL, then tell the browser to go there.
    return RedirectResponse(spotify.build_login_url())