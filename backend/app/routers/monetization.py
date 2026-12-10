from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app import audit
from app.security import get_current_user, require_role, can_access_site
from typing import List, Dict, Any, Optional
import os
import re
import uuid
from datetime import datetime, timezone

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


_GAIN_RE = re.compile(r"\$\s*([\d,]+)")


def asset_multiple() -> int:
    """Asset-value multiple applied to a monthly revenue gain (default 36x monthly = 3 years of revenue).
    Configurable because it is a valuation assumption, not a fact."""
    try:
        return max(0, min(120, int(os.getenv("ASSET_VALUE_MULTIPLE", "36"))))
    except ValueError:
        return 36


def projected_gain(rec) -> int:
    """First dollar figure in the recommendation's value statement ('Projected $1,350 /mo ...'); 0 if none."""
    m = _GAIN_RE.search(rec.value_creation or "")
    return parse_money(m.group(1)) if m else 0


def _ledger(db: Session, site_id: str, limit: int = 50):
    rows = (
        db.query(models.DBMonetizationCapture)
        .filter(models.DBMonetizationCapture.site_id == site_id)
        .order_by(models.DBMonetizationCapture.captured_at.desc())
        .limit(limit)
        .all()
    )
    # Reversed entries stay in the ledger as an audit trail but do not count toward the total.
    total = sum(
        r.monthly_gain or 0
        for r in db.query(models.DBMonetizationCapture).filter(
            models.DBMonetizationCapture.site_id == site_id,
            models.DBMonetizationCapture.reversed_at.is_(None),
        ).all()
    )
    return rows, total


@router.get("/monetization/{site_id}")
def get_monetization(site_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(get_current_user)):
    if not can_access_site(db, user, site_id):
        raise HTTPException(status_code=404, detail="Monetization recommendation opportunity not found")
    attr = db.query(models.DBRevenueAttribution).filter(models.DBRevenueAttribution.site_id == site_id).all()
    recs = db.query(models.DBMonetizationRecommendation).filter(models.DBMonetizationRecommendation.site_id == site_id).all()
    radar = db.query(models.DBMonetizationRadar).filter(models.DBMonetizationRadar.site_id == site_id).all()
    captures, total = _ledger(db, site_id)

    return {
        "site_id": site_id,
        "revenue_attribution": attr,
        "recommendations": recs,
        "radar": radar,
        "captures": captures,
        "captured_monthly_total": total,
        "asset_multiple": asset_multiple(),
    }


@router.post("/monetization/{site_id}/opportunities")
def create_opportunity(site_id: str, payload: schemas.MonetizationOpportunityCreate, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
    if not can_access_site(db, user, site_id):
        raise HTTPException(status_code=404, detail="Monetization recommendation opportunity not found")
    gain = payload.projected_monthly_gain
    rec = models.DBMonetizationRecommendation(
        id=f"mr_{uuid.uuid4().hex[:12]}",
        site_id=site_id,
        rec_type=payload.rec_type.strip(),
        target_article=payload.target_article.strip(),
        traffic=payload.traffic.strip(),
        current_revenue=payload.current_revenue.strip(),
        recommendation=payload.recommendation.strip(),
        value_creation=f"Projected {format_money(gain)} /mo",
        ctb=f"Log {format_money(gain)}/mo as captured",
    )
    db.add(rec)
    audit.record(db, user, "monetization_opportunity_created", target=rec.id, detail=f"site={site_id} projected={gain}")
    db.commit()
    return {"status": "success", "id": rec.id}


@router.post("/monetization/capture/{rec_id}")
def capture_monetization_gap(rec_id: str, payload: Optional[schemas.MonetizationCaptureRequest] = None, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
    rec = db.query(models.DBMonetizationRecommendation).filter(models.DBMonetizationRecommendation.id == rec_id).first()
    if not rec or not can_access_site(db, user, rec.site_id):
        raise HTTPException(status_code=404, detail="Monetization recommendation opportunity not found")
    site = db.query(models.DBSite).filter(models.DBSite.id == rec.site_id).first()
    if site is None:
        raise HTTPException(status_code=404, detail="Monetization recommendation opportunity not found")

    gain = payload.monthly_gain if (payload and payload.monthly_gain is not None) else projected_gain(rec)
    if gain <= 0:
        raise HTTPException(status_code=422, detail="Enter the monthly gain (in dollars) you actually captured.")

    # Claim the opportunity atomically: a concurrent second capture finds 0 rows and 404s,
    # so a gain can never be applied twice.
    claimed = db.query(models.DBMonetizationRecommendation).filter(models.DBMonetizationRecommendation.id == rec_id).delete(synchronize_session=False)
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=404, detail="Monetization recommendation opportunity not found")

    asset_delta = gain * asset_multiple()
    site.monthly_revenue = format_money(parse_money(site.monthly_revenue) + gain)
    site.asset_value = format_money(parse_money(site.asset_value) + asset_delta)

    capture = models.DBMonetizationCapture(
        id=f"mc_{uuid.uuid4().hex[:12]}",
        site_id=site.id,
        rec_type=rec.rec_type,
        target_article=rec.target_article,
        monthly_gain=gain,
        asset_delta=asset_delta,
        captured_by=user.email,
        captured_at=datetime.now(timezone.utc).isoformat(),
    )
    db.add(capture)
    audit.record(db, user, "monetization_capture", target=rec.rec_type, detail=f"gain={gain} asset_delta={asset_delta} site={site.id}")
    db.commit()

    return {
        "status": "success",
        "message": f"Logged {format_money(gain)}/mo for '{capture.target_article}'. {site.name} now tracks {site.monthly_revenue}/mo (asset value {site.asset_value}).",
        "capture_id": capture.id,
    }


@router.post("/monetization/captures/{capture_id}/reverse")
def reverse_capture(capture_id: str, db: Session = Depends(get_db), user: models.DBUser = Depends(require_role("admin"))):
    """Undo a ledger entry: subtract exactly what the capture added (stored deltas, so a later change
    to ASSET_VALUE_MULTIPLE cannot skew it). The row is kept, marked reversed, and audited."""
    cap = db.query(models.DBMonetizationCapture).filter(models.DBMonetizationCapture.id == capture_id).first()
    if not cap or not can_access_site(db, user, cap.site_id):
        raise HTTPException(status_code=404, detail="Capture not found")
    site = db.query(models.DBSite).filter(models.DBSite.id == cap.site_id).first()
    if site is None:
        raise HTTPException(status_code=404, detail="Capture not found")

    # Claim atomically: a concurrent second reversal matches 0 rows, so it can never be subtracted twice.
    claimed = (
        db.query(models.DBMonetizationCapture)
        .filter(models.DBMonetizationCapture.id == capture_id, models.DBMonetizationCapture.reversed_at.is_(None))
        .update(
            {"reversed_at": datetime.now(timezone.utc).isoformat(), "reversed_by": user.email},
            synchronize_session=False,
        )
    )
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="This capture has already been reversed.")

    site.monthly_revenue = format_money(parse_money(site.monthly_revenue) - (cap.monthly_gain or 0))
    site.asset_value = format_money(parse_money(site.asset_value) - (cap.asset_delta or 0))
    audit.record(db, user, "monetization_capture_reversed", target=capture_id, detail=f"gain={cap.monthly_gain} asset_delta={cap.asset_delta} site={site.id}")
    db.commit()
    return {
        "status": "success",
        "message": f"Reversed {format_money(cap.monthly_gain or 0)}/mo for '{cap.target_article}'. {site.name} now tracks {site.monthly_revenue}/mo (asset value {site.asset_value}).",
    }
