"""Append-only audit log helper (F-15).

Writes a single row per security-relevant action. Callers pass an existing
session; `record` flushes but does not commit so the audit row lands in the
same transaction as the action it describes (and rolls back with it).
For best-effort logging outside a transaction, use `record_safe` which
commits on a fresh session and never raises noisy failures into requests.
"""
import logging

from app import models

log = logging.getLogger(__name__)


def record(db, actor, action: str, target: str = None, detail: str = None):
    try:
        row = models.DBAuditLog(
            actor_id=getattr(actor, "id", None) if actor else None,
            actor_email=getattr(actor, "email", None) if actor else None,
            action=action,
            target=(str(target)[:500] if target is not None else None),
            detail=(str(detail)[:2000] if detail is not None else None),
        )
        db.add(row)
        db.flush()
        return row
    except Exception:
        log.warning("audit record failed action=%s", action, exc_info=True)
        try:
            db.rollback()
        except Exception:
            pass
        return None


def record_safe(actor, action: str, target: str = None, detail: str = None):
    """Best-effort audit on its own session; swallows errors (never breaks a request)."""
    try:
        from app.database import SessionLocal
        db = SessionLocal()
        try:
            record(db, actor, action, target, detail)
            db.commit()
        finally:
            db.close()
    except Exception:
        log.warning("audit record_safe failed action=%s", action, exc_info=True)
