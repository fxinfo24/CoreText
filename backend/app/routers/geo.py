from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.security import get_current_user, require_role, can_access_site
from app import audit
from typing import Dict, Any, List

router = APIRouter(tags=["GEO Studio"])

@router.get("/geo/{site_id}")
def get_geo(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(get_current_user)):
    if not can_access_site(db, user, site_id):
        raise HTTPException(status_code=404, detail="GEO visibility metrics not found")
    vis = db.query(models.DBGeoEngineVisibility).filter(models.DBGeoEngineVisibility.site_id == site_id).first()
    baits = db.query(models.DBGeoBait).filter(models.DBGeoBait.site_id == site_id).all()
    audits = db.query(models.DBGeoAudit).filter(models.DBGeoAudit.site_id == site_id).all()
    
    if not vis:
        raise HTTPException(status_code=404, detail="GEO visibility metrics not found")
        
    return {
        "site_id": site_id,
        "engine_visibility": vis,
        "baits": baits,
        "audits": audits
    }

@router.post("/geo/audit/{site_id}", response_model=schemas.GeoAuditResponse)
def run_geo_audit(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
    if not can_access_site(db, user, site_id):
        raise HTTPException(status_code=404, detail="GEO visibility metrics not found")
    # Simulated GEO verification walk (no external scan).
    audit.record_safe(user, "geo_audit_simulated", target=site_id)
    return {"status": "success", "simulated": True, "message": "Simulated GEO check recorded (no external scan performed). Review open defects below."}

@router.post("/geo/fix/{audit_id}", response_model=schemas.GeoAuditResponse)
def fix_geo_audit(audit_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
    audit = db.query(models.DBGeoAudit).filter(models.DBGeoAudit.id == audit_id).first()
    if not audit or not can_access_site(db, user, audit.site_id):
        raise HTTPException(status_code=404, detail="GEO audit defect not found")
        
    title = audit.article_title
    audit.record(db, user, "geo_fix_simulated", target=audit_id, detail=(title or "")[:200])
    db.delete(audit)
    db.commit()
    return {"status": "success", "simulated": True, "message": f"Marked GEO defect resolved (simulated, in-app only) for: {title}. No external change was made."}
