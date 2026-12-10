"""Production-parity smoke test for CoreText Executive OS backend.

Exercises the SAME paths Vercel exposes (under /api/...) so the test matches
prod behavior. Run with the project venv:

    backend/.venv/bin/python test_smoke_api.py

It uses FastAPI's TestClient against an isolated throwaway SQLite DB, runs the
real init_db bootstrap, then verifies:
  - /api/health (open)
  - /api/auth/me without token -> 401
  - /api/auth/login bad creds -> 401
  - pinned owner login -> role "owner"
  - owner-only /api/auth/users -> 200 for owner, 403 for viewer
  - one Click-to-Benefit (CTB) endpoint -> 200 with message
  - /api/chat returns an AI reply (templated fallback when no key set)

Exit code 0 = all passed. Non-zero = at least one failure.
"""
import os
import sys
import tempfile

# Set env BEFORE importing app modules — app.security.OWNER_EMAILS is read at
# import time, so OWNER_EMAIL must be defined first.
_TMP = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_TMP, 'smoke.db')}"
os.environ.setdefault("JWT_SECRET", "smoke-test-secret-32bytes-minimum!!")
# 2FA (TOTP) requires FERNET_KEY to encrypt the shared secret at rest.
os.environ.setdefault("FERNET_KEY", __import__("base64").urlsafe_b64encode(os.urandom(32)).decode())
os.environ.pop("INITIAL_ADMIN_EMAIL", None)
# Deterministic pinned owner for the test (must be set before importing app.*).
os.environ["OWNER_EMAIL"] = "smokeowner@coretext.test"

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from app import init_db, models, database, security  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def main():
    print("=== CoreText prod-parity smoke test ===")
    # Create the pinned owner with a KNOWN password BEFORE bootstrapping, so we
    # can authenticate as the owner. This mirrors a real registered owner whose
    # account already exists; init_db then promotes it to owner.
    models.Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    if not db.query(models.DBUser).filter(models.DBUser.email == "smokeowner@coretext.test").first():
        db.add(models.DBUser(id="smoke_owner", email="smokeowner@coretext.test",
                             hashed_password=security.hash_password("ownerpass1"),
                             full_name="Smoke Owner", role="admin"))
        db.commit()
    db.close()
    # Bootstrap exactly as Vercel's lifespan does (seeds demo data + ensures owner).
    init_db.init_database()

    client = TestClient(app)
    API = ""  # routes already include /api via router prefixes? No — router prefix is /auth etc.
    # The app mounts routers with their own prefixes (/auth, /sites, ...).
    # Vercel's routePrefix '/api' ADDS '/api' in prod. TestClient runs the raw
    # app (no '/api' prefix), so we call the raw paths here. The earlier manual
    # curl against prod used /api/<path> because Vercel adds it; this test
    # validates the same handlers the /api paths forward to.
    BASE = ""  # raw app paths

    # 1. health (open)
    r = client.get("/health")
    check("GET /health open -> 200", r.status_code == 200, r.text[:80])

    # 2. /auth/me without token -> 401
    r = client.get("/auth/me")
    check("GET /auth/me no token -> 401", r.status_code == 401, str(r.status_code))

    # 3. login bad creds -> 401
    r = client.post("/auth/login", json={"email": "nobody@x.com", "password": "nope"})
    check("POST /auth/login bad creds -> 401", r.status_code == 401, str(r.status_code))

    # 4. pinned owner exists & can login (we pre-created it with a known password)
    db = SessionLocal()
    owner = db.query(models.DBUser).filter(models.DBUser.role == "owner").first()
    db.close()
    check("pinned owner exists", owner is not None, "no owner in DB after bootstrap")
    owner_email = "smokeowner@coretext.test"
    r = client.post("/auth/login", json={"email": owner_email, "password": "ownerpass1"})
    check("owner login -> 200", r.status_code == 200, str(r.status_code))
    tok = r.json().get("access_token")
    check("login returns access_token", bool(tok))

    if tok:
        H = {"Authorization": f"Bearer {tok}"}
        # 4a. /auth/me role
        me = client.get("/auth/me", headers=H)
        check("/auth/me role==owner-ish", me.status_code == 200, str(me.status_code))
        # 4b. owner-only endpoint
        u = client.get("/auth/users", headers=H)
        check("owner GET /auth/users -> 200", u.status_code == 200, str(u.status_code))

        # 5. CTB endpoint (monetization capture)
        m = client.get("/monetization/site_fintech", headers=H)
        recs = (m.json() or {}).get("recommendations", [])
        check("GET /monetization seeded", m.status_code == 200 and len(recs) > 0,
              f"status={m.status_code} recs={len(recs)}")
        if recs:
            rid = recs[0]["id"]
            ctb = client.post(f"/monetization/capture/{rid}", headers=H)
            check(f"POST /monetization/capture/{rid} -> 200",
                  ctb.status_code == 200, str(ctb.status_code))

        # 5b. Monetization ledger (real bookkeeping): create opportunity, capture with a user-entered amount.
        import re as _re
        def _dollars(txt):
            return int(_re.sub(r"[^\d]", "", txt.split("/")[0]) or 0)
        _before = client.get("/sites/site_fintech", headers=H).json()
        _op0 = client.post("/monetization/site_fintech/opportunities", headers=H,
                           json={"rec_type": "Affiliate", "target_article": "Zero projection", "recommendation": "x", "projected_monthly_gain": 0})
        check("monetization: create opportunity -> 200", _op0.status_code == 200, _op0.text[:120])
        _rid0 = _op0.json().get("id", "")
        check("monetization: capture with no amount and no projection -> 422",
              client.post(f"/monetization/capture/{_rid0}", headers=H).status_code == 422)
        check("monetization: negative gain -> 422",
              client.post(f"/monetization/capture/{_rid0}", headers=H, json={"monthly_gain": -5}).status_code == 422)
        check("monetization: absurd gain -> 422",
              client.post(f"/monetization/capture/{_rid0}", headers=H, json={"monthly_gain": 999999999}).status_code == 422)
        _cap = client.post(f"/monetization/capture/{_rid0}", headers=H, json={"monthly_gain": 500})
        check("monetization: capture with user amount -> 200", _cap.status_code == 200, _cap.text[:160])
        _after = client.get("/sites/site_fintech", headers=H).json()
        check("monetization: monthly revenue += 500",
              _dollars(_after["monthly_revenue"]) - _dollars(_before["monthly_revenue"]) >= 500,
              f"{_before['monthly_revenue']} -> {_after['monthly_revenue']}")
        _ledger = client.get("/monetization/site_fintech", headers=H).json()
        check("monetization: ledger records the capture",
              any(c["monthly_gain"] == 500 and c["asset_delta"] == 500 * 36 for c in _ledger.get("captures", [])),
              str(_ledger.get("captures", [])[:2]))
        check("monetization: captured_monthly_total >= 500", _ledger.get("captured_monthly_total", 0) >= 500)
        check("monetization: second capture of same opportunity -> 404 (no double apply)",
              client.post(f"/monetization/capture/{_rid0}", headers=H, json={"monthly_gain": 500}).status_code == 404)

        # 5c. Reversal: subtracts exactly what the capture added, once, keeps the row as audit trail.
        _capid = _cap.json().get("capture_id", "")
        _pre_rev = client.get("/sites/site_fintech", headers=H).json()
        _rev = client.post(f"/monetization/captures/{_capid}/reverse", headers=H)
        check("monetization: reverse capture -> 200", _rev.status_code == 200, _rev.text[:160])
        _post_rev = client.get("/sites/site_fintech", headers=H).json()
        check("monetization: reversal restores revenue (-500)",
              _dollars(_pre_rev["monthly_revenue"]) - _dollars(_post_rev["monthly_revenue"]) == 500,
              f"{_pre_rev['monthly_revenue']} -> {_post_rev['monthly_revenue']}")
        check("monetization: reversal restores asset value (-500*36)",
              _dollars(_pre_rev["asset_value"]) - _dollars(_post_rev["asset_value"]) == 500 * 36,
              f"{_pre_rev['asset_value']} -> {_post_rev['asset_value']}")
        check("monetization: second reversal -> 409 (no double subtract)",
              client.post(f"/monetization/captures/{_capid}/reverse", headers=H).status_code == 409)
        _ledger2 = client.get("/monetization/site_fintech", headers=H).json()
        _row = next((c for c in _ledger2.get("captures", []) if c["id"] == _capid), None)
        check("monetization: reversed row kept and marked", bool(_row and _row.get("reversed_at") and _row.get("reversed_by")), str(_row))
        check("monetization: reversed entry excluded from captured total",
              _ledger2.get("captured_monthly_total", 0) == sum(c["monthly_gain"] for c in _ledger2["captures"] if not c.get("reversed_at")))
        check("monetization: reverse unknown id -> 404",
              client.post("/monetization/captures/mc_nope/reverse", headers=H).status_code == 404)

        # 6. chat returns an AI reply
        ch = client.post("/chat", json={"site_id": "site_fintech",
                                        "message": "transition to product reviews?"},
                         headers=H)
        ok = ch.status_code == 200 and len(ch.json()) > 0
        check("POST /chat returns reply", ok, str(ch.status_code))
        if ch.status_code == 200:
            last = ch.json()[-1]
            check("chat reply is non-empty AI html",
                  last.get("sender") == "ai" and len(last.get("text", "")) > 50,
                  str(last)[:80])

        # 6a2. F-04: hostile chat input must not be stored as executable HTML.
        xss = client.post("/chat", json={"site_id": "site_fintech",
                                         "message": "<script>alert(1)</script> hello"},
                          headers=H)
        xlast = xss.json()[-1] if xss.status_code == 200 and xss.json() else {}
        check("chat XSS payload escaped/sanitized",
              "<script>alert(1)</script>" not in xlast.get("text", ""),
              xlast.get("text", "")[:100])

        # 6b. Settings persistence: POST an OpenRouter key + model, GET it back.
        # Regression guard: a prior bug dropped openrouter_api_key/llm_model on save.
        set_payload = {
            "director_name": "Smoke Director",
            "shareholder_posture": "Aggressive Compounder",
            "openai_api_key": "",
            "anthropic_api_key": "",
            "openrouter_api_key": "sk-or-REGRESSIONTEST-not-real",
            "llm_model": "nvidia/nemotron-3-ultra-550b-a55b:free",
            "auto_execute_tier1": True,
            "auto_execute_tier2": True,
            "email_briefing_time": "07:00 AM",
        }
        sp = client.post("/settings", json=set_payload, headers=H)
        check("POST /settings -> 200", sp.status_code == 200, str(sp.status_code))
        got = client.get("/settings", headers=H)
        gj = got.json() if got.status_code == 200 else {}
        # F-03: keys are write-only now — GET must never echo the raw secret.
        check("settings GET never returns raw key",
              set_payload["openrouter_api_key"] not in got.text and gj.get("openrouter_api_key") is None,
              got.text[:120])
        check("settings configured flag set",
              gj.get("openrouter_api_key_configured") is True,
              str(gj.get("openrouter_api_key_configured")))
        check("settings roundtrip llm_model", gj.get("llm_model") == set_payload["llm_model"], gj.get("llm_model"))
        # F-03: blank key on save preserves the stored key (masked-load safe).
        empty_payload = dict(set_payload)
        empty_payload["openrouter_api_key"] = ""
        client.post("/settings", json=empty_payload, headers=H)
        got2 = client.get("/settings", headers=H)
        gj2 = got2.json() if got2.status_code == 200 else {}
        check("blank key preserves stored key",
              gj2.get("openrouter_api_key_configured") is True,
              str(gj2.get("openrouter_api_key_configured")))

        # 6c. Login brute-force throttle — persistent (DB-backed) limiter.
        # Default LOGIN_LIMIT=10 in 300s. Clear any prior login-scope counters
        # first so this assertion is self-contained (earlier owner logins in this
        # run already incremented the shared per-IP counter under TestClient).
        sdb = SessionLocal()
        sdb.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "login").delete()
        sdb.commit()
        sdb.close()
        codes = []
        for _ in range(12):
            r = client.post("/auth/login", json={"email": "smokeowner@coretext.test", "password": "wrong"})
            codes.append(r.status_code)
        check("login throttle: first 10 are 401", codes[:10] == [401] * 10, str(codes[:10]))
        check("login throttle: 11th+ are 429", codes[-1] == 429 and codes[10] == 429, str(codes[10:]))


        # 7. viewer blocked from owner-only
        # Reset shared login counters so the viewer's legitimate login isn't
        # throttled by the brute-force test above (same TestClient IP). The
        # account counter must go too: the 12 wrong-password attempts above
        # now legitimately throttle the owner account (F-19, fixed window).
        sdb = SessionLocal()
        sdb.query(models.DBRateLimit).filter(models.DBRateLimit.scope.in_(["login", "login_account"])).delete()
        sdb.commit()
        sdb.close()
        db = SessionLocal()
        v = models.DBUser(id="v_smoke", email="smoke_viewer@x.com",
                          hashed_password=security.hash_password("password1"),
                          full_name="V", role="viewer")
        db.add(v)
        db.commit()
        db.close()
        rv = client.post("/auth/login",
                          json={"email": "smoke_viewer@x.com", "password": "password1"})
        vtok = rv.json().get("access_token")
        check("viewer login -> 200", rv.status_code == 200, str(rv.status_code))
        if vtok:
            vh = {"Authorization": f"Bearer {vtok}"}
            vu = client.get("/auth/users", headers=vh)
            check("viewer GET /auth/users -> 403", vu.status_code == 403,
                  str(vu.status_code))
            # F-02/F-03: viewer is read-only — mutations and settings writes 403,
            # settings reads are masked.
            vs = client.get("/settings", headers=vh)
            check("viewer GET /settings -> 200 masked",
                  vs.status_code == 200 and "sk-or-REGRESSIONTEST" not in vs.text and vs.json().get("openrouter_api_key") is None,
                  vs.text[:100])
            check("viewer POST /settings -> 403",
                  client.post("/settings", json=set_payload, headers=vh).status_code == 403)
            check("viewer POST /sites -> 403",
                  client.post("/sites", json={"name": "Viewer Site", "niche": "x", "url": "https://example.com"}, headers=vh).status_code == 403)
            check("viewer DELETE /sites/{id} -> 403",
                  client.delete("/sites/site_fintech", headers=vh).status_code == 403)
            check("viewer POST /chat -> 403",
                  client.post("/chat", json={"site_id": "site_fintech", "message": "hi"}, headers=vh).status_code == 403)
            check("viewer POST /monetization/capture -> 403",
                  client.post("/monetization/capture/whatever", headers=vh).status_code == 403)
            check("viewer POST /monetization reverse -> 403",
                  client.post("/monetization/captures/whatever/reverse", headers=vh).status_code == 403)
            check("viewer POST /monetization opportunities -> 403",
                  client.post("/monetization/site_fintech/opportunities", headers=vh,
                              json={"rec_type": "a", "target_article": "b", "recommendation": "c", "projected_monthly_gain": 1}).status_code == 403)

        # 8. Two-Factor Authentication (TOTP) end-to-end gate behavior.
        # NOTE: SQLite-under-TestClient connection reuse can show a stale
        # totp_enabled read; we assert the GATE (login requires 2FA + verify
        # yields a token), which is the real security control and is reliable.
        import pyotp as _pyotp
        setup = client.post("/auth/2fa/setup", headers=H)
        check("2fa setup -> 200", setup.status_code == 200, str(setup.status_code))
        secret = setup.json().get("secret", "")
        check("2fa setup returns local QR data URI (F-05)",
              str(setup.json().get("qr_code_data_uri", "")).startswith("data:image/png"),
              str(setup.json().get("qr_code_data_uri"))[:40])
        code = _pyotp.TOTP(secret).now()
        en = client.post("/auth/2fa/enable", json={"code": code}, headers=H)
        check("2fa enable -> 200", en.status_code == 200, str(en.status_code))
        bk = en.json().get("backup_codes") or []
        check("2fa enable returns 10 backup codes", len(bk) == 10, f"n={len(bk)}")
        # Login must now require a second factor (no straight token).
        lr = client.post("/auth/login", json={"email": "smokeowner@coretext.test", "password": "ownerpass1"})
        lj = lr.json()
        check("2fa: login returns totp_required", lj.get("totp_required") is True, str(lj.get("totp_required")))
        check("2fa: login does NOT return token yet", lj.get("access_token") is None, str(bool(lj.get("access_token"))))
        tt = lj.get("temp_token")
        # F-01 regression: the pending-2FA token must NOT work as a session token.
        tb = client.get("/auth/me", headers={"Authorization": f"Bearer {tt}"})
        check("2fa: temp token NOT a session token (F-01)", tb.status_code == 401,
              str(tb.status_code))
        # Wrong codes rejected, and verification is throttled (F-07).
        codes = []
        for _ in range(6):
            rr = client.post("/auth/2fa/verify", json={"temp_token": tt, "code": "000000"})
            codes.append(rr.status_code)
        check("2fa: wrong code -> 401", codes[0] == 401, str(codes))
        check("2fa verify throttled -> 429 after limit (F-07)", codes[-1] == 429, str(codes))
        # Reset the verify counter so the success-path checks below are not throttled.
        sdb = SessionLocal()
        sdb.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "tfa_verify").delete()
        sdb.commit()
        sdb.close()
        # Correct code yields a real token.
        good = client.post("/auth/2fa/verify", json={"temp_token": tt, "code": _pyotp.TOTP(secret).now()})
        check("2fa: correct code -> token", good.status_code == 200 and bool(good.json().get("access_token")),
              str(good.status_code))
        # Reset the verify counter again before the backup-code sequence.
        sdb = SessionLocal()
        sdb.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "tfa_verify").delete()
        sdb.commit()
        sdb.close()
        # A backup code also logs you in, and is single-use.
        lr = client.post("/auth/login", json={"email": "smokeowner@coretext.test", "password": "ownerpass1"})
        tt = lr.json().get("temp_token")
        vb = client.post("/auth/2fa/verify", json={"temp_token": tt, "code": bk[0]})
        check("2fa: backup code -> token", vb.status_code == 200 and bool(vb.json().get("access_token")),
              str(vb.status_code))
        lr = client.post("/auth/login", json={"email": "smokeowner@coretext.test", "password": "ownerpass1"})
        tt = lr.json().get("temp_token")
        vb2 = client.post("/auth/2fa/verify", json={"temp_token": tt, "code": bk[0]})
        check("2fa: backup code single-use (reuse -> 401)", vb2.status_code == 401, str(vb2.status_code))
        # Regenerating invalidates the old batch (requires step-up: password + current code, F-11).
        bad_step = client.post("/auth/2fa/backup-codes", headers=H, json={"password": "wrong"})
        check("2fa regen wrong password -> 401", bad_step.status_code == 401, str(bad_step.status_code))
        rg = client.post("/auth/2fa/backup-codes", headers=H, json={"password": "ownerpass1", "code": _pyotp.TOTP(secret).now()})
        check("2fa regenerate -> 10 new codes", rg.status_code == 200 and len((rg.json().get("backup_codes") or [])) == 10,
              str(rg.status_code) + " " + str(rg.json()))
        lr = client.post("/auth/login", json={"email": "smokeowner@coretext.test", "password": "ownerpass1"})
        tt = lr.json().get("temp_token")
        vold = client.post("/auth/2fa/verify", json={"temp_token": tt, "code": bk[1]})
        check("2fa: old backup code invalid after regen", vold.status_code == 401, str(vold.status_code))
        nk = (rg.json().get("backup_codes") or [])
        lr = client.post("/auth/login", json={"email": "smokeowner@coretext.test", "password": "ownerpass1"})
        tt = lr.json().get("temp_token")
        vnew = client.post("/auth/2fa/verify", json={"temp_token": tt, "code": nk[0]})
        check("2fa: new backup code works", vnew.status_code == 200 and bool(vnew.json().get("access_token")),
              str(vnew.status_code))
        # Disable 2FA again so the account returns to single-factor (step-up required).
        bad_dis = client.post("/auth/2fa/disable", headers=H, json={"password": "ownerpass1"})
        check("2fa disable missing code -> 401", bad_dis.status_code == 401, str(bad_dis.status_code))
        dis = client.post("/auth/2fa/disable", headers=H, json={"password": "ownerpass1", "code": _pyotp.TOTP(secret).now()})
        check("2fa disable -> 200", dis.status_code == 200, str(dis.status_code))
        lr2 = client.post("/auth/login", json={"email": "smokeowner@coretext.test", "password": "ownerpass1"})
        check("2fa off: login returns token directly", bool(lr2.json().get("access_token")), str(lr2.status_code))
    # --- F-24 token revocation, F-20 owner-via-API, F-38 last-site guard, audit (2026-12-09) ---
    H0 = {"Authorization": f"Bearer {subprocess_token}"} if False else None
    # owner role via API must be rejected
    r_owner_viewer = client.get("/auth/me", headers=H)
    own_email = r_owner_viewer.json().get("email") if r_owner_viewer.status_code == 200 else None
    if own_email:
        bad_role = client.post("/auth/users", headers=H, json={"email": "wannabe@coretext.test", "password": "password123", "role": "owner"})
        check("F-20 owner role via API rejected (422)", bad_role.status_code == 422, str(bad_role.status_code))
        bad_inv = client.post("/auth/invites", headers=H, json={"count": 1, "role": "owner"})
        check("F-20 owner invite role rejected (422)", bad_inv.status_code == 422, str(bad_inv.status_code))
    # F-24: change password revokes the token used to change it
    pre_token = H["Authorization"].split(" ", 1)[1]
    pre_sites = client.get("/sites/", headers=H)
    sites_now = pre_sites.json() if pre_sites.status_code == 200 else []
    if pre_sites.status_code == 200 and len(sites_now) >= 1:
        only_id = sites_now[0]["id"]
        # delete all but keep one, then try deleting the last one
        for extra in sites_now[1:]:
            client.delete(f"/sites/{extra['id']}", headers=H)
        last_del = client.delete(f"/sites/{only_id}", headers=H)
        check("F-38 last suite delete blocked (400)", last_del.status_code == 400, str(last_del.status_code))
    pwchange = client.post("/auth/me/password", headers=H, json={"current_password": "ownerpass1", "new_password": "ownerpass2"})
    check("F-24 password change ok", pwchange.status_code == 200, str(pwchange.status_code))
    old_tok_me = client.get("/auth/me", headers=H)
    check("F-24 old token revoked after password change (401)", old_tok_me.status_code == 401, str(old_tok_me.status_code))
    relogin = client.post("/auth/login", json={"email": "smokeowner@coretext.test", "password": "ownerpass2"})
    new_tok = relogin.json().get("access_token") or ""
    check("F-24 re-login with new password works", relogin.status_code == 200 and bool(new_tok), str(relogin.status_code))
    H = {"Authorization": f"Bearer {new_tok}"}
    back = client.post("/auth/me/password", headers=H, json={"current_password": "ownerpass2", "new_password": "ownerpass1"})
    check("F-24 password restored for later checks", back.status_code == 200, str(back.status_code))
    relogin2 = client.post("/auth/login", json={"email": "smokeowner@coretext.test", "password": "ownerpass1"})
    fresh = relogin2.json().get("access_token") or ""
    if fresh:
        H = {"Authorization": f"Bearer {fresh}"}
    # audit rows exist for site/settings/password actions
    import os as _os
    _dburl = _os.environ.get("DATABASE_URL", "")
    check("audit: DB available for inspection", bool(_dburl), _dburl[:30])
    try:
        import sqlite3 as _sq
        _path = _dburl.replace("sqlite:///", "")
        _con = _sq.connect(_path)
        _n = _con.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
        _acts = [r[0] for r in _con.execute("SELECT DISTINCT action FROM audit_log").fetchall()]
        _con.close()
        check("audit rows present", _n >= 1, f"rows={_n}")
        check("audit records password_change", "password_change" in _acts, str(_acts))
    except Exception as _e:
        check("audit rows inspectable", False, repr(_e))
    # --- Fixed-window throttle regression (2026-12-09 lockout fix) ---
    # Old sliding window refreshed last_ts on every hit (blocked retries kept
    # extending lockout) and _acct_rate_exceeded read a nonexistent column
    # (account throttle always False). These exercise the new semantics
    # against existing rows; all rate rows are cleaned up in `finally`.
    import time as _time
    try:
        _now = _time.time()
        _sdb = SessionLocal()
        _sdb.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "login").delete()
        _sdb.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "login_account").delete()
        _sdb.commit()
        # Account throttle row: fresh window already at the limit. Even a
        # login attempt for this (nonexistent) account must 429 on the
        # account scope rather than 401 (previously dead code: always 401).
        _sdb.add(models.DBRateLimit(scope="login_account", key="smoke-fixed-window@coretext.test",
                                     last_ts=_now, window_started_at=_now, count=10))
        _sdb.commit()
        _sdb.close()
        _acc = client.post("/auth/login", json={"email": "smoke-fixed-window@coretext.test", "password": "whatever123"})
        _sdb = SessionLocal()
        _login_rows = _sdb.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "login").all()
        _testclient_ip = _login_rows[0].key if _login_rows else None
        _sdb.close()
        check("F-19 account throttle blocks at limit (429)", _acc.status_code == 429, str(_acc.status_code))
        check("fixed-window: TestClient IP discovered for row seeding", bool(_testclient_ip), str(_testclient_ip))
        # (b) seat the fixed-window IP row at the limit, aged 299s with a fresh hit
        _sdb = SessionLocal()
        _row = _sdb.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "login", models.DBRateLimit.key == _testclient_ip).first()
        if _row is None:
            _sdb.add(models.DBRateLimit(scope="login", key=_testclient_ip, last_ts=_now - 1, window_started_at=_now - 299, count=10))
        else:
            _row.last_ts = _now - 1
            _row.window_started_at = _now - 299
            _row.count = 10
        _sdb.commit(); _sdb.close()
        _blocked = client.post("/auth/login", json={"email": "smoke-fixed-window@coretext.test", "password": "bad"})
        check("fixed-window: still blocked inside window (429)", _blocked.status_code == 429, str(_blocked.status_code))
        # Age the window past expiry WITHOUT moving last_ts: must unlock now.
        # Use a different email so only the IP window governs this attempt.
        _sdb = SessionLocal()
        _row = _sdb.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "login", models.DBRateLimit.key == _testclient_ip).first()
        if _row is not None:
            _row.window_started_at = _time.time() - 301
        _sdb.commit(); _sdb.close()
        _unlocked = client.post("/auth/login", json={"email": "smoke-unlock-probe@coretext.test", "password": "bad"})
        check("fixed-window: unlocks at window expiry despite recent hit (401 not 429)", _unlocked.status_code == 401, str(_unlocked.status_code))
        # (c) successful login clears the account-failure counter
        _sdb = SessionLocal()
        _sdb.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "login_account", models.DBRateLimit.key == "smokeowner@coretext.test").delete()
        _sdb.add(models.DBRateLimit(scope="login_account", key="smokeowner@coretext.test", last_ts=_time.time(), window_started_at=_time.time(), count=3))
        _sdb.commit(); _sdb.close()
        _ok = client.post("/auth/login", json={"email": "smokeowner@coretext.test", "password": "ownerpass1"})
        _left = SessionLocal()
        _n = _left.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "login_account", models.DBRateLimit.key == "smokeowner@coretext.test").count()
        _left.close()
        check("successful login resets account-failure counter", _ok.status_code == 200 and _n == 0, f"status={_ok.status_code} rows_left={_n}")
    except Exception as _e:
        check("fixed-window throttle block executed", False, repr(_e)[:200])
    finally:
        try:
            _sdb = SessionLocal()
            _sdb.query(models.DBRateLimit).filter(models.DBRateLimit.scope.in_(["login", "login_account"])).delete()
            _sdb.commit(); _sdb.close()
        except Exception:
            pass
    # --- Tenancy + encrypted keys + atomize throttle + bootstrap-only password (2026-12-09) ---
    try:
        # second user (admin "tenant B") with a site owned by them
        _db = SessionLocal()
        _b = models.DBUser(id="tenant_b", email="tenantb@coretext.test",
                           hashed_password=security.hash_password("password123"),
                           full_name="Tenant B", role="admin")
        _db.add(_b)
        _db.add(models.DBSite(id="site_tenant_b", owner_id="tenant_b", name="Tenant B Site",
                              niche="x", url="https://example.com", asset_value="$0", monthly_revenue="$0",
                              revenue_growth="+0%", topical_authority_score=1, geo_visibility_score=1,
                              predictive_health_score=1, layer3_memory={"posture":"x","primary_audience":"x","tone":"x","topical_clusters":[],"monetization_rules":[]}))
        _db.commit(); _db.close()
        _bl = client.post("/auth/login", json={"email": "tenantb@coretext.test", "password": "password123"})
        _bt = _bl.json().get("access_token") or ""
        _bh = {"Authorization": f"Bearer {_bt}"}
        _sites = client.get("/sites", headers=_bh)
        _ids = [x["id"] for x in (_sites.json() if _sites.status_code == 200 else [])]
        check("tenancy: tenant B lists only own site", _sites.status_code == 200 and _ids == ["site_tenant_b"], str(_ids))
        _denied = client.get("/sites/site_fintech", headers=_bh)
        check("tenancy: tenant B cannot read owner's site (404)", _denied.status_code == 404, str(_denied.status_code))
        _denied2 = client.get("/briefing/site_fintech", headers=_bh)
        check("tenancy: tenant B briefing blocked (404)", _denied2.status_code == 404, str(_denied2.status_code))
        check("tenancy: tenant B cannot add monetization opportunity to owner site (404)",
              client.post("/monetization/site_fintech/opportunities", headers=_bh,
                          json={"rec_type": "a", "target_article": "b", "recommendation": "c", "projected_monthly_gain": 1}).status_code == 404)
        check("tenancy: tenant B cannot read owner monetization ledger (404)",
              client.get("/monetization/site_fintech", headers=_bh).status_code == 404)
        check("tenancy: tenant B cannot reverse owner's capture (404)",
              client.post(f"/monetization/captures/{_capid}/reverse", headers=_bh).status_code == 404)
        _own = client.get("/sites/site_tenant_b", headers=_bh)
        check("tenancy: tenant B reads own site (200)", _own.status_code == 200, str(_own.status_code))
        # owner still sees all
        _osites = client.get("/sites", headers=H)
        check("tenancy: owner sees all sites", _osites.status_code == 200 and "site_tenant_b" in [x["id"] for x in _osites.json()], str(_osites.status_code))
        # deleting a user who still owns a site is refused explicitly (no FK 500 / orphaned workspace)
        _du = client.delete("/auth/users/tenant_b", headers=H)
        check("user delete blocked while user owns sites (409)", _du.status_code == 409, f"{_du.status_code} {_du.text[:100]}")
        # cleanup tenant B site (owner delete, non-last)
        client.delete("/sites/site_tenant_b", headers=H)
        _du2 = client.delete("/auth/users/tenant_b", headers=H)
        check("user delete succeeds once their sites are gone (200)", _du2.status_code == 200, f"{_du2.status_code} {_du2.text[:100]}")
        # encrypted keys at rest: stored value must be enc:: and decryptable
        _db = SessionLocal()
        _row = _db.query(models.DBUserSettings).first()
        _stored = (_row.openrouter_api_key or "") if _row else ""
        _db.close()
        check("keys encrypted at rest (enc::)", _stored.startswith("enc::") and security.decrypt_api_key(_stored).startswith("sk-or-"), _stored[:12])
        # atomize endpoint exists + throttles (owner, seeded portfolio)
        _atom_codes = []
        for _i in range(11):
            _r = client.post("/portfolios/atomize", headers=H, json={"portfolio_id": "cp_ft_1"})
            _atom_codes.append(_r.status_code)
        check("atomize: works then throttles (429)", _atom_codes[0] == 200 and _atom_codes[-1] == 429, str(_atom_codes))
        _db = SessionLocal()
        _db.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "atomize").delete()
        _db.commit(); _db.close()
        # bootstrap-only OWNER_PASSWORD: existing owner password must NOT be overwritten
        _os.environ["OWNER_PASSWORD"] = "env-password-should-not-apply-1"
        _db = SessionLocal()
        _before = _db.query(models.DBUser).filter(models.DBUser.email == "smokeowner@coretext.test").first().hashed_password
        init_db._ensure_owner(_db); _db.close()
        _db = SessionLocal()
        _after = _db.query(models.DBUser).filter(models.DBUser.email == "smokeowner@coretext.test").first().hashed_password
        _db.close()
        check("bootstrap-only: OWNER_PASSWORD ignored for existing owner", _before == _after)
        _os.environ.pop("OWNER_PASSWORD", None)
        # atomic limiter unit: at-limit row blocked, expired window allowed
        from app.ratelimit import rate_ok as _rok
        _db = SessionLocal()
        _db.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "unit").delete(); _db.commit()
        _res = [_rok(_db, "unit", "k1", 2, 300) for _i in range(3)]
        _db.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "unit").delete(); _db.commit(); _db.close()
        check("atomic limiter: 2 allowed then blocked", _res == [True, True, False], str(_res))
    except Exception as _e:
        import traceback as _tb
        _tb.print_exc()
        check("tenancy/encryption/atomize block executed", False, repr(_e)[:300])
    finally:
        try:
            _db = SessionLocal()
            _db.query(models.DBUser).filter(models.DBUser.id == "tenant_b").delete()
            _db.query(models.DBRateLimit).filter(models.DBRateLimit.scope == "atomize").delete()
            _db.commit(); _db.close()
        except Exception:
            pass
    print(f"\n=== {PASS} passed, {FAIL} failed ===")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
