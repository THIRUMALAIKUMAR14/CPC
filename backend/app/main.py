"""FastAPI application. Run from backend/:  uvicorn app.main:app --port 8000"""
from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import get_settings
from app.ocr.ocr_engine import get_ocr_engine
from app.ocr.visual import barcode_backend
from app.rules_loader import get_ruleset

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


def _warm_ocr() -> None:
    try:
        get_ocr_engine().warmup()
    except Exception:  # error is kept on the engine and reported by /api/health
        log.warning("OCR warm-up failed; /api/analyze will retry on first request")


from app.db import close_db, init_db

@asynccontextmanager
async def lifespan(app: FastAPI):
    rs = get_ruleset()  # fail fast on an invalid rules.json
    log.info("Loaded %d rules (version %s)", len(rs.rules), rs.rules_version)
    log.info("Barcode backend: %s", barcode_backend())
    await init_db()
    if get_settings().ocr_warmup_on_startup:
        threading.Thread(target=_warm_ocr, name="ocr-warmup", daemon=True).start()
    yield
    await close_db()


app = FastAPI(
    title="Label Declaration Screening API",
    description="Legal Metrology (Packaged Commodities) Rules, 2011 - preliminary label screening.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
