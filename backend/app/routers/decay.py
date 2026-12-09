from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.security import get_current_user, require_role, can_access_site
from app import audit
from typing import List

router = APIRouter(tags=["Preemptive Decay Shield"])

@router.get("/decay/{site_id}", response_model=List[schemas.DecayItem])
def get_decay_items(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(get_current_user)):
    if not can_access_site(db, user, site_id):
        raise HTTPException(status_code=404, detail="Decay warning item not found")
    items = db.query(models.DBDecayItem).filter(models.DBDecayItem.site_id == site_id).all()
    return items

@router.post("/decay/shield/{decay_id}")
def deploy_decay_shield(decay_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
    item = db.query(models.DBDecayItem).filter(models.DBDecayItem.id == decay_id).first()
    if not item or not can_access_site(db, user, item.site_id):
        raise HTTPException(status_code=404, detail="Decay warning item not found")
        
    site = db.query(models.DBSite).filter(models.DBSite.id == item.site_id).first()
    title = item.title
    audit.record(db, user, "decay_shield_simulated", target=decay_id, detail=(title or "")[:200])
    db.delete(item)
    
    # Bump site predictive health score to simulate immediate shielding
    if site and site.predictive_health_score < 100:
        site.predictive_health_score = min(100, site.predictive_health_score + 1)
        
    db.commit()
    return {"status": "success", "simulated": True, "message": f"Decay shield recorded (simulated, in-app only) for '{title}'. No external refresh was performed."}
