from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.security import get_current_user, require_role, site_visible, ROLE_OWNER
from app import audit
from typing import List

router = APIRouter(tags=["Hive Collective Network"])

@router.get("/hive", response_model=List[schemas.HiveLearning])
def get_hive_learnings(db: Session = Depends(get_db), user: models.DBUser = Depends(get_current_user)):
    hives = db.query(models.DBHiveLearning).all()
    if user.role == ROLE_OWNER:
        return hives
    visible_names = {s.name for s in db.query(models.DBSite).all() if site_visible(user, s)}
    return [h for h in hives if h.origin_site in visible_names and h.target_site in visible_names]

@router.post("/hive/transfer/{hive_id}")
def transfer_hive_strategy(hive_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
    hive = db.query(models.DBHiveLearning).filter(models.DBHiveLearning.id == hive_id).first()
    if not hive:
        raise HTTPException(status_code=404, detail="Collective learning insight not found")
        
    origin = hive.origin_site
    target = hive.target_site
    learning = hive.learning_summary
    plan = hive.adaptation_plan
    # Apply to target site rows when resolvable (F-38): best-effort — name match,
    # no fake cross-site IDs. Deleting the learning is the only hard mutation.
    _origin_site = db.query(models.DBSite).filter(models.DBSite.name == origin).first()
    if user.role != ROLE_OWNER and not (site_visible(user, _origin_site)):
        raise HTTPException(status_code=404, detail="Collective learning insight not found")
    target_site = db.query(models.DBSite).filter(models.DBSite.name == target).first()
    if target_site is not None and not site_visible(user, target_site):
        target_site = None
    if target_site is not None:
        l2 = db.query(models.DBLayer2Niche).filter(models.DBLayer2Niche.site_id == target_site.id).first()
        if l2 is not None:
            highlights = list(l2.geo_ai_highlights or [])
            note = f"[Hive transfer from {origin}] {plan}"
            if note not in highlights:
                highlights.append(note)
                l2.geo_ai_highlights = highlights[-20:]  # keep bounded
    db.delete(hive)
    audit.record(db, user, "hive_transfer_simulated", target=target, detail=f"from={origin}")
    db.commit()

    return {
        "status": "success",
        "message": f"Simulated hive transfer recorded: '{origin}' -> '{target}'. Learning marked applied locally; no external system was updated."
    }
