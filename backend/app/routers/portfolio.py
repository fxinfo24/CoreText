from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.security import get_current_user, require_role
from app.ai_engine import atomize_brief
from app import audit
from typing import List

router = APIRouter(tags=["Content Opportunity Portfolio"])

@router.get("/portfolios/{site_id}", response_model=List[schemas.ContentPortfolio])
def get_portfolios(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(get_current_user)):
    items = db.query(models.DBContentPortfolio).filter(models.DBContentPortfolio.site_id == site_id).all()
    return items

@router.post("/portfolios/recalculate/{site_id}", response_model=List[schemas.ContentPortfolio])
def recalculate_portfolios(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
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
    if not item:
        raise HTTPException(status_code=404, detail="Content portfolio asset not found")
        
    settings = db.query(models.DBUserSettings).first()
    openai_key = settings.openai_api_key if settings else None
    anthropic_key = settings.anthropic_api_key if settings else None
    openrouter_key = settings.openrouter_api_key if settings else None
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
