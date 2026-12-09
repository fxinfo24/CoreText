from contextlib import asynccontextmanager
import logging
import os
import time

logger = logging.getLogger(__name__)
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from app.database import Base, engine, SessionLocal
from app import init_db as _init_db
from app.routers import (
    auth,
    sites,
    briefing,
    nervous_system,
    routing,
    portfolio,
    geo,
    decay,
    monetization,
    competitors,
    hive,
    chat
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs on every serverless cold start (Vercel @vercel/python does NOT execute
    # run.py, so schema creation/seeding must happen here). Idempotent.
    try:
        _init_db.init_database()
    except Exception as e:  # never block startup on a transient DB error
        logger.warning("init_database skipped/failed: %s", e)
    yield


_CLEANUP_EVERY_SEC = 3600
_last_cleanup = [0.0]


def _cleanup_rate_limits() -> None:
    """Best-effort purge of stale rate-limit rows (F-19).

    Rate windows are <=600s in practice; anything idle >24h is dead weight.
    Runs at most hourly and never fails startup/a request.
    """
    try:
        now = time.time()
        if now - _last_cleanup[0] < _CLEANUP_EVERY_SEC:
            return
        _last_cleanup[0] = now
        from app.database import SessionLocal as _SL
        from app import models as _m
        db = _SL()
        try:
            cutoff = now - (24 * 3600)
            n = db.query(_m.DBRateLimit).filter(_m.DBRateLimit.last_ts < cutoff).delete(synchronize_session=False)
            if n:
                db.commit()
        finally:
            db.close()
    except Exception:
        logger.warning("rate-limit cleanup failed", exc_info=True)


class _CleanupMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        _cleanup_rate_limits()
        return await call_next(request)


_IS_PROD = (
    os.getenv("VERCEL_ENV") == "production"
    or os.getenv("APP_ENV", "").strip().lower() == "production"
    or os.getenv("ENVIRONMENT", "").strip().lower() == "production"
)

app = FastAPI(
    title="CoreText Executive OS Core API",
    description="Fully Predictive Shareholder Asset Compounding Backend",
    version="2.0.0",
    lifespan=lifespan,
    # Do not publish the API schema/docs on the production deployment (F-17).
    docs_url=None if _IS_PROD else "/docs",
    redoc_url=None if _IS_PROD else "/redoc",
    openapi_url=None if _IS_PROD else "/openapi.json",
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Baseline browser headers on every API response (F-16)."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        return response


app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(_CleanupMiddleware)
# CORS: restrict to known origins (Vercel prod + preview + local dev).
# Comma-separated CORS_ORIGINS env; falls back to the app's own Vercel domain + localhost.
def _cors_origins():
    env = os.getenv("CORS_ORIGINS", "").strip()
    if env:
        return [o.strip() for o in env.split(",") if o.strip()]
    return [
        "https://coretext.vercel.app",
        "https://coretext-eight.vercel.app",
        "https://coretext-eight-git-main-fxinfo24s-projects.vercel.app",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    # Bearer-token auth uses no cookies, so credentials are disabled and only
    # the headers the SPA actually sends are allowed (F-30).
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# Include all modular sub-routers
app.include_router(auth.router)
app.include_router(sites.router)
app.include_router(briefing.router)
app.include_router(nervous_system.router)
app.include_router(routing.router)
app.include_router(portfolio.router)
app.include_router(geo.router)
app.include_router(decay.router)
app.include_router(monetization.router)
app.include_router(competitors.router)
app.include_router(hive.router)
app.include_router(chat.router)

@app.get("/")
def read_root():
    return {
        "status": "online",
        "engine": "Cortex Executive OS Compounding API",
        "version": "2.0.0",
        "posture": "Shareholder Asset Command"
    }


@app.get("/health")
def health():
    return {"status": "ok"}
