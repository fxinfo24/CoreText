"""Authentication & authorization helpers (JWT + bcrypt + TOTP 2FA).

Tokens are signed with JWT_SECRET (env). Passwords are hashed with bcrypt via passlib.
TOTP secrets are encrypted at rest with Fernet (FERNET_KEY env) — never stored plaintext.
All protected routers depend on `get_current_user` from this module.
"""
import logging
import os
import json

logger = logging.getLogger(__name__)
import base64
import jwt
import pyotp
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.database import get_db
from app import models

# --- Config -----------------------------------------------------------------
_INSECURE_JWT_DEFAULT = "change-me-in-production"
JWT_SECRET = os.getenv("JWT_SECRET", "")
# Fail closed: never sign tokens with a public/default secret. Local dev can
# opt out explicitly with ALLOW_INSECURE_JWT_SECRET=1 (and still gets a
# warning). Production (Vercel) must set a strong JWT_SECRET (>=32 chars).
if (
    not JWT_SECRET
    or JWT_SECRET == _INSECURE_JWT_DEFAULT
    or len(JWT_SECRET) < 32
):
    if os.getenv("ALLOW_INSECURE_JWT_SECRET") == "1":
        JWT_SECRET = JWT_SECRET or "dev-only-insecure-jwt-secret-change-me"
        logger.warning("JWT_SECRET is missing/weak; using an insecure dev fallback because ALLOW_INSECURE_JWT_SECRET=1")
    else:
        raise RuntimeError(
            "JWT_SECRET is not configured securely. Set JWT_SECRET to a random "
            "value of at least 32 characters in the environment (Vercel dashboard "
            "in production), or set ALLOW_INSECURE_JWT_SECRET=1 for local dev only."
        )
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))  # 24h default
# Short-lived token issued after password check, before 2FA code is verified.
JWT_TEMP_EXPIRE_MINUTES = int(os.getenv("JWT_TEMP_EXPIRE_MINUTES", "5"))

TOTP_ISSUER = os.getenv("TOTP_ISSUER", "CoreText Executive OS")

# --- Secret encryption (Fernet) ----------------------------------------------
# The TOTP shared secret is encrypted before it touches the database. If
# FERNET_KEY is missing we refuse to store secrets (fail closed, never plaintext).
_FERNET_KEY = os.getenv("FERNET_KEY")
_fernet = None
if _FERNET_KEY:
    try:
        from cryptography.fernet import Fernet
        _fernet = Fernet(_FERNET_KEY.encode() if _FERNET_KEY.startswith("-----") or len(_FERNET_KEY) == 44 else _FERNET_KEY)
    except Exception as _e:
        # Fail closed with a clear error: a malformed FERNET_KEY must never
        # silently fall back to plaintext storage (F-32).
        raise RuntimeError(
            "FERNET_KEY is set but invalid. Generate a 32-byte url-safe "
            "base64 key and set it in the environment."
        ) from _e


def encrypt_secret(plain: str) -> str:
    if not _fernet:
        raise RuntimeError(
            "FERNET_KEY is not configured — cannot encrypt TOTP secret. "
            "Set FERNET_KEY (a 32-byte url-safe base64 key) in the environment."
        )
    return _fernet.encrypt(plain.encode()).decode()


def decrypt_secret(cipher: str) -> str:
    if not _fernet:
        raise RuntimeError("FERNET_KEY is not configured — cannot decrypt TOTP secret.")
    return _fernet.decrypt(cipher.encode()).decode()

# The Super-Admin (owner) is pinned by email. The owner is the only role that
# can manage OTHER users' roles/accounts, and can never be demoted/deactivated/
# deleted (see auth.py guards). Override via OWNER_EMAIL env (comma-list).
OWNER_EMAILS = [
    e.strip().lower()
    for e in os.getenv("OWNER_EMAIL", "fxinfo24@gmail.com").split(",")
    if e.strip()
]

ROLE_OWNER = "owner"
ROLE_ADMIN = "admin"
ROLE_VIEWER = "viewer"
VALID_ROLES = (ROLE_OWNER, ROLE_ADMIN, ROLE_VIEWER)


def is_owner(user) -> bool:
    return bool(user) and user.role == ROLE_OWNER



# --- Tenant visibility (multi-user site isolation) ---------------------------
def site_visible(user, site) -> bool:
    """Owner sees all; admin sees own or unowned (legacy/shared) sites;
    viewer sees only sites explicitly owned by them (usually none until granted)."""
    if user is None or site is None:
        return False
    if user.role == ROLE_OWNER:
        return True
    oid = getattr(site, "owner_id", None)
    if oid is None:
        # Legacy unassigned site: backfilled to owner on boot; until then only
        # owner/admin may see it (never a plain viewer by accident).
        return user.role == ROLE_ADMIN
    return oid == user.id


def can_access_site(db, user, site_id: str):
    """Return site if visible to user else None (callers 404, no existence leak)."""
    site = db.query(models.DBSite).filter(models.DBSite.id == site_id).first()
    if site is None or not site_visible(user, site):
        return None
    return site


def encrypt_api_key(plain: str) -> str:
    """Encrypt LLM key at rest with Fernet when configured; else store as-is
    prefixed marker so reads stay compatible. Requires FERNET_KEY in prod."""
    v = (plain or "").strip()
    if not v:
        return ""
    if v.startswith("enc::"):
        return v
    if _fernet:
        return "enc::" + encrypt_secret(v)
    return v


def decrypt_api_key(stored: str) -> str:
    v = (stored or "").strip()
    if not v:
        return ""
    if v.startswith("enc::"):
        try:
            return decrypt_secret(v[5:])
        except Exception:
            return ""
    return v

def is_protected_owner(email: str) -> bool:
    return email.strip().lower() in OWNER_EMAILS

# passlib bcrypt context (no native bcrypt import needed)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def hash_password(password: str) -> str:
    # bcrypt rejects >72 bytes; truncate defensively (passlib<1.8 quirk with bcrypt>=4.1)
    return pwd_context.hash(password.encode("utf-8")[:72].decode("utf-8", "ignore"))


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return pwd_context.verify(plain.encode("utf-8")[:72].decode("utf-8", "ignore"), hashed)
    except Exception:
        return False


def create_access_token(user: models.DBUser) -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES)
    payload = {
        "sub": user.id,
        "email": user.email,
        "role": user.role,
        "typ": "session",
        # Bumped on password change/admin reset to revoke older sessions (F-24).
        # Pre-F-24 tokens lack this claim and are treated as version 0.
        "tv": getattr(user, "token_version", 0) or 0,
        "exp": expires,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


_DUMMY_HASH = None


def _dummy_hash() -> str:
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = pwd_context.hash("coretext-dummy-password-for-timing-parity")
    return _DUMMY_HASH


def authenticate(db: Session, email: str, password: str) -> Optional[models.DBUser]:
    user = db.query(models.DBUser).filter(models.DBUser.email == email).first()
    if not user or not user.is_active:
        # Constant-ish work vs. real user so valid/invalid accounts are harder
        # to distinguish by response timing (F-29). Response body is already generic.
        verify_password(password, _dummy_hash())
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


# --- 2FA (TOTP) --------------------------------------------------------------
def generate_totp_secret() -> str:
    """Return a new base32 TOTP secret (plaintext; encrypt before storing)."""
    return pyotp.random_base32()


def totp_provisioning_uri(email: str, secret: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=TOTP_ISSUER)


def verify_totp(secret: str, code: str) -> bool:
    # Allow a 1-step clock-skew window on each side.
    return pyotp.TOTP(secret).verify(code, valid_window=1)


def generate_backup_codes(n: int = 10) -> list[str]:
    """Return n random recovery codes like 'XXXX-XXXX' (plaintext; hash before storing)."""
    import secrets
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no ambiguous chars (0/O,1/I)
    codes = []
    for _ in range(n):
        part1 = "".join(secrets.choice(alphabet) for _ in range(4))
        part2 = "".join(secrets.choice(alphabet) for _ in range(4))
        codes.append(f"{part1}-{part2}")
    return codes


def hash_backup_codes(codes: list[str]) -> str:
    """Bcrypt-hash each code; return a JSON-encoded list of hashes for storage."""
    hashes = [pwd_context.hash(c) for c in codes]
    return json.dumps(hashes)


def verify_backup_code(stored_json: Optional[str], code: str) -> tuple[bool, Optional[str]]:
    """If `code` matches one unused backup code, return (True, updated_json_with_code_removed).

    Backup codes are single-use: a matched code is consumed (dropped) so it cannot be
    reused. Returns (False, None) if no match or nothing stored.
    """
    if not stored_json:
        return False, None
    try:
        hashes = json.loads(stored_json)
    except Exception:
        return False, None
    norm = code.strip().upper()
    remaining = []
    matched = False
    for h in hashes:
        if not matched and pwd_context.verify(norm, h):
            matched = True
            continue  # consume this code
        remaining.append(h)
    if not matched:
        return False, None
    return True, json.dumps(remaining)


# --- Two-step login tokens ---------------------------------------------------
def create_temp_token(user: models.DBUser) -> str:
    """Short-lived token proving password succeeded; 2FA code still required.

    Carries a distinct `typ` (`totp_pending`) so it can NEVER be accepted as a
    session token: get_current_user requires typ == "session".
    """
    expires = datetime.now(timezone.utc) + timedelta(minutes=JWT_TEMP_EXPIRE_MINUTES)
    payload = {
        "sub": user.id,
        "email": user.email,
        "totp_pending": True,
        "typ": "totp_pending",
        "exp": expires,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_temp_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if not payload.get("totp_pending") or payload.get("typ") != "totp_pending":
            return None
        return payload
    except jwt.PyJWTError:
        return None


def get_current_user(
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> models.DBUser:
    """Dependency that resolves the current user from a Bearer token.

    Returns 401 if missing/invalid/expired. Use on any router that must be
    protected.
    """
    cred_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise cred_exc
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        # Allow-list real session tokens only. A pending-2FA (`totp_pending`)
        # token — or any token without typ="session" — must never authenticate
        # a protected route (F-01: previously the temp token worked as a full
        # bearer token for 5 minutes, defeating 2FA).
        if payload.get("typ") != "session" or payload.get("totp_pending"):
            raise cred_exc
        user_id = payload.get("sub")
        if not user_id:
            raise cred_exc
    except jwt.PyJWTError:
        raise cred_exc
    user = db.query(models.DBUser).filter(models.DBUser.id == user_id).first()
    if not user or not user.is_active:
        raise cred_exc
    # Revocation: a password change bumps token_version, invalidating every
    # session issued before it (F-24). Tokens predating this claim read as 0.
    if (payload.get("tv") or 0) != (getattr(user, "token_version", 0) or 0):
        raise cred_exc
    return user


def require_role(*roles: str):
    """Dependency factory: restrict an endpoint to specific roles.

    `owner` always satisfies any role requirement (superuser passthrough).
    Usage: `@router.delete("/x", dependencies=[Depends(require_role("admin"))])`
    """

    def checker(user: models.DBUser = Depends(get_current_user)) -> models.DBUser:
        if is_owner(user):
            return user
        if roles and user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action",
            )
        return user

    return checker
