from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.security import get_current_user, require_role
from app.ai_engine import generate_chat_reply
from typing import List
from datetime import datetime, timezone
import os
import time
import uuid
from sqlalchemy import and_ as _and

router = APIRouter(tags=["Conversational Co-Director AI"])

CHAT_LIMIT = int(os.getenv("CHAT_RATE_LIMIT", "30"))
CHAT_WINDOW_SEC = int(os.getenv("CHAT_RATE_WINDOW", "300"))
CHAT_HISTORY_MAX = int(os.getenv("CHAT_HISTORY_MAX", "200"))


def _client_ip(request: Request) -> str:
    if request:
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
        real = request.headers.get("x-real-ip")
        if real:
            return real.strip()
    return request.client.host if (request and request.client) else "unknown"


def _rate_ok(db: Session, scope: str, key: str, limit: int, window: int) -> bool:
    # Fixed window anchored at window_started_at (mirrors auth._rate_ok):
    # blocked attempts never extend the window. Legacy rows fall back to last_ts.
    now = time.time()
    row = (
        db.query(models.DBRateLimit)
        .filter(_and(models.DBRateLimit.scope == scope, models.DBRateLimit.key == key))
        .first()
    )
    if row is None:
        db.add(models.DBRateLimit(scope=scope, key=key, last_ts=now, window_started_at=now, count=1))
        db.commit()
        return True
    ws = row.window_started_at if getattr(row, "window_started_at", None) else row.last_ts
    if ws is None or now - ws >= window:
        row.window_started_at = now
        row.last_ts = now
        row.count = 1
        db.commit()
        return True
    if row.count >= limit:
        return False
    row.count += 1
    row.last_ts = now
    db.commit()
    return True


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/chat/{site_id}", response_model=List[schemas.ChatMessage])
def get_chat_history(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(get_current_user)):
    msgs = (
        db.query(models.DBChatMessage)
        .filter(models.DBChatMessage.site_id == site_id)
        .order_by(models.DBChatMessage.timestamp.desc(), models.DBChatMessage.id.desc())
        .limit(CHAT_HISTORY_MAX)
        .all()
    )
    return list(reversed(msgs))

@router.post("/chat", response_model=List[schemas.ChatMessage])
def send_chat_message(req: schemas.ChatRequest, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin")), request: Request = None):
    # Cost/abuse throttle (F-08). Admin-only already enforced, but a compromised
    # admin account must not be able to drain LLM quota unboundedly.
    throttle_key = f"{getattr(user, 'id', 'anon')}:{_client_ip(request)}"
    if not _rate_ok(db, "chat", throttle_key, CHAT_LIMIT, CHAT_WINDOW_SEC):
        raise HTTPException(status_code=429, detail="Too many chat requests. Please wait a few minutes.")

    site = db.query(models.DBSite).filter(models.DBSite.id == req.site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    site_name = site.name if site else "Your Enterprise Asset"

    # Save user message (real timestamp, F-12)
    user_msg = models.DBChatMessage(
        id=str(uuid.uuid4()),
        site_id=req.site_id,
        sender="user",
        text=req.message,
        timestamp=_iso_now(),
    )
    db.add(user_msg)

    # Generate intelligent reply
    settings = db.query(models.DBUserSettings).first()
    openai_key = settings.openai_api_key if settings else None
    anthropic_key = settings.anthropic_api_key if settings else None
    openrouter_key = settings.openrouter_api_key if settings else None
    llm_model = settings.llm_model if settings else "openai/gpt-4o-mini"

    reply_html = generate_chat_reply(
        site_name=site_name,
        user_query=req.message,
        openai_key=openai_key,
        anthropic_key=anthropic_key,
        openrouter_key=openrouter_key,
        llm_model=llm_model,
    )

    from app.ai_engine import sanitize_html
    ai_msg = models.DBChatMessage(
        id=str(uuid.uuid4()),
        site_id=req.site_id,
        sender="ai",
        text=sanitize_html(reply_html),
        timestamp=_iso_now(),
    )
    db.add(ai_msg)
    db.commit()

    # Return bounded history (F-12)
    msgs = (
        db.query(models.DBChatMessage)
        .filter(models.DBChatMessage.site_id == req.site_id)
        .order_by(models.DBChatMessage.timestamp.desc(), models.DBChatMessage.id.desc())
        .limit(CHAT_HISTORY_MAX)
        .all()
    )
    return list(reversed(msgs))
