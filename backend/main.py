"""
backend/main.py — FastAPI application entry point
To start (run from the backend/ directory):
    PYTHONPATH=. uvicorn main:app --reload

The data pipeline (fetch, classify, encode) is not exposed over HTTP; run it
locally with the scripts in backend/scripts/.
"""

import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from litscope import searcher
from routers import labels, papers, stats, search

log = logging.getLogger("litscope")
_warm_up_error: str | None = None


def _warm_up():
    global _warm_up_error
    try:
        searcher.warm_up()
    except Exception as e:   # surfaced via /api/health instead of crashing startup
        _warm_up_error = f"{type(e).__name__}: {e}"
        log.exception("Search warm-up failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the model and embeddings in the background so the port opens at once
    # and the first user search does not pay the load cost.
    threading.Thread(target=_warm_up, daemon=True).start()
    yield


app = FastAPI(title="LitScope API", version="2.0", lifespan=lifespan)


# Turn unexpected errors into JSON {detail} like HTTPException does. Declared before
# CORS so CORS wraps it and error responses still carry CORS headers — otherwise the
# browser reports an opaque network error instead of the message.
@app.middleware("http")
async def json_errors(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception as exc:
        log.exception("Unhandled error on %s", request.url.path)
        return JSONResponse(status_code=500, content={"detail": f"Internal error: {type(exc).__name__}"})


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
        "https://whoiskiwi-litscope.hf.space",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    info = searcher.status()
    if _warm_up_error:
        return {"status": "error", "error": _warm_up_error, **info}
    return {"status": "ok" if info["ready"] else "starting", **info}


app.include_router(papers.router)
app.include_router(stats.router)
app.include_router(search.router)
app.include_router(labels.router)

# Registered last: a "/" mount would otherwise shadow the /api routes above.
frontend_dist = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
if os.path.isdir(frontend_dist):
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
