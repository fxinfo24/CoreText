from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app import audit
from app.security import get_current_user, require_role, can_access_site
from typing import List, Dict, Any
import re

router = APIRouter(tags=["Monetization Intelligence"])


_MONEY_RE = re.compile(r"^\s*\$?\s*(-?[\d,]+(?:\.\d+)?)\s*(?:/\s*mo)?\s*$", re.I)


def parse_money(value: str) -> int:
    """Parse a legacy free-text money string like '$4,500 /mo' to integer dollars (F-13).

    Accepts optional leading '$', thousands separators, and an optional '/mo'
    suffix. Malformed/unparseable input returns 0 instead of raising, so a bad
    legacy row cannot 500 the capture endpoint; the caller still proceeds and
    the recommendation is consumed. Negative values clamp to 0.
    """
    if value is None:
        return 0
    m = _MONEY_RE.match(str(value))
    if not m:
        return 0
    cleaned = m.group(1).replace(",", "")
    try:
        amt = int(float(cleaned))
    except Exception:
        return 0
    return max(0, amt)


def format_money(amount: int) -> str:
    return f"${max(0, int(amount)):,}"


@router.get("/monetization/{site_id}")
def get_monetization(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(get_current_user)):
    if not can_access_site(db, user, site_id):
        raise HTTPException(status_code=404, detail="Monetization recommendation opportunity not found")
    attr = db.query(models.DBRevenueAttribution).filter(models.DBRevenueAttribution.site_id == site_id).all()
    recs = db.query(models.DBMonetizationRecommendation).filter(models.DBMonetizationRecommendation.site_id == site_id).all()
    radar = db.query(models.DBMonetizationRadar).filter(models.DBMonetizationRadar.site_id == site_id).all()

    return {
        "site_id": site_id,
        "revenue_attribution": attr,
        "recommendations": recs,
        "radar": radar
    }

@router.post("/monetization/capture/{rec_id}")
def capture_monetization_gap(rec_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
    rec = db.query(models.DBMonetizationRecommendation).filter(models.DBMonetizationRecommendation.id == rec_id).first()
    if not rec or not can_access_site(db, user, rec.site_id):
        raise HTTPException(status_code=404, detail="Monetization recommendation opportunity not found")

    site = db.query(models.DBSite).filter(models.DBSite.id == rec.site_id).first()

    # Increase monthly revenue stats (robust legacy money parsing, F-13).
    # This is a SIMULATED in-app projection only (F-14) — no real money/webhook.
    added_val = 1350
    if "149" in (rec.recommendation or ""):
        added_val = 3800
    elif "300" in (rec.recommendation or ""):
        added_val = 5400

    if site:
        rev_val = parse_money(site.monthly_revenue)
        new_rev = rev_val + added_val
        site.monthly_revenue = format_money(new_rev)
        asset_val = parse_money(site.asset_value)
        new_asset = asset_val + (added_val * 36)
        site.asset_value = format_money(new_asset)

    rec_type = rec.rec_type
    target = rec.target_article
    db.delete(rec)
    audit.record(db, user, "monetization_capture_simulated", target=rec_type, detail=f"added=${added_val} site={rec.site_id}")
    db.commit()

    return {
        "status": "success",
        "message": f"Simulated capture recorded for '{rec_type}' on '{target}' (+${added_val:,}/mo projected in-app). No real revenue/webhook was moved."
    }
