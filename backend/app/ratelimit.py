"""Atomic fixed-window rate limiter (F-19).

Single conditional UPDATE increments the counter only when the window is
expired or still under the limit, so concurrent serverless instances cannot
both slip past the limit via read-modify-write. Blocked attempts touch no
timestamps, so retries never extend a lockout.
"""
import time
from sqlalchemy import case as _case
from sqlalchemy import update as _update, or_ as _or, func as _func
from sqlalchemy.exc import IntegrityError
from app import models


def rate_ok(db, scope: str, key: str, limit: int, window: int) -> bool:
    now = time.time()
    expire_before = now - window
    # Ensure the row exists (unique index on (scope,key) makes this race-safe).
    try:
        db.add(models.DBRateLimit(scope=scope, key=key, last_ts=now, window_started_at=now, count=0))
        db.commit()
    except IntegrityError:
        db.rollback()
    anchor = _func.coalesce(models.DBRateLimit.window_started_at, models.DBRateLimit.last_ts)
    expired = anchor <= expire_before
    # Allowed iff window expired (reset to 1) or count < limit (increment).
    result = db.execute(
        _update(models.DBRateLimit)
        .where(models.DBRateLimit.scope == scope, models.DBRateLimit.key == key)
        .where(_or(expired, models.DBRateLimit.count < limit))
        .values(
            count=_case((expired, 1), else_=models.DBRateLimit.count + 1),
            window_started_at=_case((expired, now), else_=models.DBRateLimit.window_started_at),
            last_ts=now,
        )
    )
    db.commit()
    return (getattr(result, "rowcount", 0) or 0) == 1
