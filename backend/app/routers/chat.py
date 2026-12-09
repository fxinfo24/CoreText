from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.security import get_current_user, require_role, can_access_site, decrypt_api_key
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
    from app.ratelimit import rate_ok
    return rate_ok(db, scope, key, limit, window)


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/chat/{site_id}", response_model=List[schemas.ChatMessage])
def get_chat_history(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(get_current_user)):
    if not can_access_site(db, user, site_id):
        raise HTTPException(status_code=404, detail="Site not found")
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

    site = can_access_site(db, user, req.site_id)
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
    openai_key = decrypt_api_key(settings.openai_api_key) if settings else None
    anthropic_key = decrypt_api_key(settings.anthropic_api_key) if settings else None
    openrouter_key = decrypt_api_key(settings.openrouter_api_key) if settings else None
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
