from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.security import get_current_user, require_role, can_access_site
from app import audit
from typing import Dict, List

router = APIRouter(tags=["Decision Routing"])

@router.get("/decisions/{site_id}")
def get_decisions(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(get_current_user)):
    if not can_access_site(db, user, site_id):
        raise HTTPException(status_code=404, detail="Decision item not found")
    items = db.query(models.DBDecisionItem).filter(models.DBDecisionItem.site_id == site_id).all()
    
    decisions = {
        "tier1": [],
        "tier2": [],
        "tier3": [],
        "tier4": []
    }
    
    for item in items:
        if item.tier in decisions:
            decisions[item.tier].append(item)
            
    return decisions

@router.post("/decisions/execute/{decision_id}")
def execute_decision(decision_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
    item = db.query(models.DBDecisionItem).filter(models.DBDecisionItem.id == decision_id).first()
    if not item or not can_access_site(db, user, item.site_id):
        raise HTTPException(status_code=404, detail="Decision item not found")
        
    item.status = "Executed (simulated)"
    audit.record(db, user, "decision_executed_simulated", target=decision_id, detail=(item.action or "")[:200])
    db.commit()
    return {"status": "success", "simulated": True, "message": f"Recorded decision as executed (simulated, in-app only): {item.action}"}
