from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas, audit
from app.ai_engine import atomize_brief
from app.security import get_current_user, require_role, can_access_site, decrypt_api_key
from typing import List
import os, time
from sqlalchemy import and_ as _and

router = APIRouter(tags=["Content Portfolio"])
ATOMIZE_LIMIT = int(os.getenv("ATOMIZE_RATE_LIMIT", "10"))
ATOMIZE_WINDOW_SEC = int(os.getenv("ATOMIZE_RATE_WINDOW", "300"))

def _atomize_rate_ok(db, user_id):
    from app.ratelimit import rate_ok
    return rate_ok(db, "atomize", str(user_id), ATOMIZE_LIMIT, ATOMIZE_WINDOW_SEC)


@router.get("/portfolios/{site_id}", response_model=List[schemas.ContentPortfolio])
def get_portfolios(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(get_current_user)):
    if not can_access_site(db, user, site_id):
        raise HTTPException(status_code=404, detail="Content portfolio asset not found")
    items = db.query(models.DBContentPortfolio).filter(models.DBContentPortfolio.site_id == site_id).all()
    return items

@router.post("/portfolios/recalculate/{site_id}", response_model=List[schemas.ContentPortfolio])
def recalculate_portfolios(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
    if not can_access_site(db, user, site_id):
        raise HTTPException(status_code=404, detail="Content portfolio asset not found")
    items = db.query(models.DBContentPortfolio).filter(models.DBContentPortfolio.site_id == site_id).all()

    # Honest no-op (F-14): no external re-indexing signal exists, so scores
    # are NEVER mutated here (previously random lifts were fabricated).
    for item in items:
        item.opp_score = max(0, min(100, item.opp_score or 0))
        item.demand_score = max(0, min(100, item.demand_score or 0))
        item.monetization_score = max(0, min(100, item.monetization_score or 0))

    audit.record(db, user, "portfolio_recalculate_simulated", target=site_id)
    db.commit()
    return items

class AtomizeRequest(schemas.BaseModel):
    portfolio_id: str

@router.post("/portfolios/atomize", response_model=schemas.AtomizationResponse)
def atomize_portfolio(req: AtomizeRequest, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
    item = db.query(models.DBContentPortfolio).filter(models.DBContentPortfolio.id == req.portfolio_id).first()
    if not item or not can_access_site(db, user, item.site_id):
        raise HTTPException(status_code=404, detail="Content portfolio asset not found")
    if not _atomize_rate_ok(db, user.id):
        raise HTTPException(status_code=429, detail="Too many atomize requests. Please wait a few minutes.")
        
    settings = db.query(models.DBUserSettings).first()
    openai_key = decrypt_api_key(settings.openai_api_key) if settings else None
    anthropic_key = decrypt_api_key(settings.anthropic_api_key) if settings else None
    openrouter_key = decrypt_api_key(settings.openrouter_api_key) if settings else None
    llm_model = settings.llm_model if settings else "openai/gpt-4o-mini"

    res = atomize_brief(
        core_title=item.title,
        cluster=item.cluster,
        openai_key=openai_key,
        anthropic_key=anthropic_key,
        openrouter_key=openrouter_key,
        llm_model=llm_model,
    )
    return res
