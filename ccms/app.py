"""Web service: an upload page for officers and POST /api/classify.

Privacy: the PDF is read in memory, classified, and dropped. Nothing is written
to disk, nothing is logged except timing/size, and no third-party AI service is
called - the model runs inside this process.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

from fastapi import FastAPI, File, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from .classify import Classifier
from .knowledge import DEPARTMENTS
from .parse import NotAPdf

MAX_BYTES = 4 * 1024 * 1024  # Vercel's request limit is 4.5 MB
STATIC = Path(__file__).resolve().parents[1] / "static"
VERSION = "1.0.0"

log = logging.getLogger("ccms")
app = FastAPI(title="CCMS petition classifier", version=VERSION,
              description="Reads a High Court petition PDF and says whether the State must answer it, and which department.")
_clf: Classifier | None = None


def classifier() -> Classifier:
    global _clf
    if _clf is None:
        _clf = Classifier()
    return _clf


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": message})


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html", media_type="text/html")


@app.get("/api/health")
def health():
    m = classifier().model
    return {"status": "ok", "version": VERSION, "model": m.meta, "classes": len(m.classes)}


@app.get("/api/departments")
def departments():
    return {"departments": DEPARTMENTS}


@app.post("/api/classify")
async def classify(request: Request, file: UploadFile | None = File(None),
                   detail: bool = Query(False, description="add the full explanation used by the web page")):
    if file is None:
        return _error(400, "send the PDF as multipart form field 'file'")
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return _error(413, f"file is larger than {MAX_BYTES // (1024 * 1024)} MB")
    if not data:
        return _error(400, "the uploaded file is empty")
    t0 = time.perf_counter()
    try:
        decision = classifier().classify_bytes(data)
    except NotAPdf as exc:
        return _error(415, str(exc))
    ms = (time.perf_counter() - t0) * 1000
    log.info("classified %d bytes in %.0f ms", len(data), ms)  # no content, no file name
    body = decision.detail() if detail else decision.api()
    if detail:
        body["ms"] = round(ms)
    return JSONResponse(body, headers={"Cache-Control": "no-store"})
