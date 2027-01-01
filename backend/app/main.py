"""The web server: the event API, the portal API and the pages."""
import hmac
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles

from . import db
from .config import FRONTEND, settings
from .engine.manager import Manager
from .llm.files import find_tesseract
from .portal import api, auth

VERSION = "v14"          # shows which version is really live


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.create_tables()
    auth.prepare_accounts()
    app.state.manager = Manager()
    await app.state.manager.resume()
    yield


app = FastAPI(title="Golden Hour", lifespan=lifespan)


@app.post("/events")
async def events(request: Request, authorization: str = Header("")):
    if not hmac.compare_digest(authorization, f"Bearer {settings.city_key}"):
        raise HTTPException(401, "Wrong key")
    request.app.state.manager.receive(await request.json())
    return {"ok": True}


@app.api_route("/health", methods=["GET", "HEAD"])      # uptime monitors ask with HEAD
def health(request: Request):
    return {"ok": True, "version": VERSION, "scan_reader": "tesseract" if find_tesseract() else "vision model only",
            "city": request.app.state.manager.city_link}


app.include_router(api.router)

if FRONTEND.exists():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="pages")
