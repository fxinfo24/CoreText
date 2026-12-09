from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.security import get_current_user, require_role, can_access_site
from app import audit
from typing import List, Dict, Any

router = APIRouter(tags=["Competitive Radar"])

@router.get("/competitors/{site_id}")
def get_competitors_and_trends(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(get_current_user)):
    if not can_access_site(db, user, site_id):
        raise HTTPException(status_code=404, detail="Intercepted trend opportunity not found")
    comps = db.query(models.DBCompetitor).filter(models.DBCompetitor.site_id == site_id).all()
    trends = db.query(models.DBInterceptedTrend).filter(models.DBInterceptedTrend.site_id == site_id).all()
    
    return {
        "site_id": site_id,
        "competitors": comps,
        "intercepted_trends": trends
    }

@router.post("/competitors/intercept/{trend_id}")
def intercept_trend(trend_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
    trend = db.query(models.DBInterceptedTrend).filter(models.DBInterceptedTrend.id == trend_id).first()
    if not trend or not can_access_site(db, user, trend.site_id):
        raise HTTPException(status_code=404, detail="Intercepted trend opportunity not found")
        
    topic = trend.topic
    audit.record(db, user, "competitor_intercept_simulated", target=trend_id, detail=(topic or "")[:200])
    db.delete(trend)
    db.commit()
    
    return {
        "status": "success",
        "simulated": True,
        "message": f"Trend marked intercepted (simulated, in-app only): '{topic[:32]}...'. No external sprint was dispatched."
    }
