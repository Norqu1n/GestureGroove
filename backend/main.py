# Import the FastAPI class. FastAPI is the framework that turns
# normal Python functions into web endpoints.
from fastapi import FastAPI

# Create the application object. Everything we add later
# (/predict, /control, ...) gets attached to this one object.
app = FastAPI()

# This line is a "decorator". It says:
# "When someone sends a GET request to the address /health,
#  run the function right below."
@app.get("/health")
def health():
    # Whatever we return is automatically converted to JSON,
    # the standard data format for web APIs.
    return {"status": "ok"}