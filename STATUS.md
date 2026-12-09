# STATUS.md — CoreText stabilization (CoreText-Analysis.md)

## Project status
- **Date of latest update:** 2026-12-09
- **Scope / source of truth:** `CoreText-Analysis.md` (end-to-end audit, HEAD `370964f`, analysis only) is authoritative. This pass implements the prioritized/high findings and a safe subset of the remaining items; items that require product/schema/infra decisions or cannot be proven locally are left **Partially completed / Deferred** with evidence and next steps.
- **Overall state:** Backend smoke + frontend production build pass locally after this pass. The repo is **closer to reviewable** for the addressed security/correctness items, but **not fully “done”** against every F-xx in the analysis (notably true tenant isolation, durable key storage/rotation, cookie+CSRF migration, Alembic migrations, full audit coverage on every mutation, full a11y sweep, and full live-tenant/browser verification of every flow).
- **Build / tests / startup (evidence):**
  - `cd backend && JWT_SECRET=smoke-test-secret-32bytes-minimum!! /tmp/coretext-fix-venv/bin/python test_smoke_api.py` → **62 passed, 0 failed** (exit 0, latest run for the `c83ed19` lockout-fix validation; includes fixed-window throttle checks).
  - Focused inline checks (temp SQLite + TestClient, same venv): profile 200, wrong-password change 401, correct password change 200 + re-login 200, chat timestamp ISO `T` present, `parse_money('$4,500 /mo')==4500` / malformed -> `0`, empty site name -> 422, empty chat -> 422, audit rows written = 2. (command recorded in validation log.)
  - `cd frontend && npm run build` → **exit 0** (`vite v5.4.21`, built; chunk-size warning only, pre-existing).
  - `cd frontend && npm audit --omit=dev` → **0 vulnerabilities**.
  - Backend module compile: `ALLOW_INSECURE_JWT_SECRET=1 /tmp/coretext-fix-venv/bin/python -m py_compile backend/app/*.py backend/app/routers/*.py backend/test_smoke_api.py` → OK.
  - Startup: not re-run as a long-lived process in this pass; smoke/inline checks import the real app and exercise routes. `run_coretext.sh` was patched for broken-venv self-heal (not executed end-to-end here).

## Differences from the analysis / assumptions
- **F-02 tenancy (analysis “fix option A”) not fully implemented.** The analysis calls for ownership/tenancy isolation; the codebase currently has a single shared workspace model with no `owner_id` on sites. Implementing real per-user tenancy would be a breaking schema/product change (and risky without migrations/Neon). This pass enforces **role-based mutation gates + owner-only settings writes** (already present from prior batch) and keeps reads authenticated; it does **not** claim tenant isolation.
- **F-35 Alembic not introduced.** Existing project has no Alembic; adding it safely requires baseline/migration history coordination. `create_all()` still creates missing tables (`audit_log` will be created on fresh DBs) and existing `_migrate_*` column helpers remain the compatibility mechanism.
- **F-25 preview data isolation** cannot be proven from code alone; `.env.example`/docs note the risk. No Vercel env change performed.
- **F-19 rate limit “atomic DB update / shared store”** only partially addressed: DB-backed limiter retained, cleanup added, client IP prefers forwarded header; no Redis/atomic SQL upsert refactor (would need dialect-specific change + load testing).
- **F-15 audit coverage** is partial (model + helper + hooks for register/profile/password/2FA disable-regen/monetization capture/hive transfer). Not every mutation emits an audit row yet.
- **F-28 a11y** is minimal/targeted (Toast `role=status`/`aria-live`; Settings step-up labels/placeholders; Atomize action wording). A full modal/dialog focus-trap/aria sweep is not done.
- **F-34/F-36 docs**: only small, concrete doc-adjacent fixes were made (`.env.example` existed; gitignore/run script/CI). AGENTS/README were not broadly rewritten to avoid drift without product confirmation.
- **F-37 legacy `test_api.py`** not deleted (untouched; not run). Smoke script is the validated path.

## Task tracker

| ID | Task | Status | Files changed | Validation | Notes |
|---|---|---|---|---|---|
| F-01 | Session vs temp-2FA token separation (`typ`) | Completed (prior batch, re-validated) | `backend/app/security.py`, `backend/app/routers/auth.py`, `backend/test_smoke_api.py` | smoke 47/47 PASS | Temp token rejected by session `get_current_user`; forced re-login on deploy. |
| F-06 | JWT secret fail-fast + prod demo-admin seed guard | Completed (prior batch, re-validated) | `backend/app/security.py`, `backend/app/init_db.py` | smoke/compile PASS | `ALLOW_INSECURE_JWT_SECRET=1` only for local dev. |
| F-07 | Login 2FA verify throttled | Completed (prior batch, re-validated) | `backend/app/routers/auth.py`, `backend/test_smoke_api.py` | smoke PASS (429 after limit) | DB-backed per IP/sub. |
| F-02/F-03 | RBAC mutation gates + settings key masking/write-only | Partially completed | `backend/app/routers/*.py`, `backend/app/schemas.py`, `frontend/src/api.ts`, `frontend/src/components/SettingsModal.tsx`, `backend/test_smoke_api.py` | smoke PASS; frontend build PASS | **Missing:** true per-user/site tenancy/ownership isolation (schema/product decision). |
| F-04 | Stored-XSS defense (server sanitize + frontend DOMPurify + CSP) | Completed (prior batch, re-validated) | `backend/app/ai_engine.py`, `backend/app/routers/chat.py`, `frontend/src/components/tabs/ChatTab.tsx`, `vercel.json` | smoke PASS (XSS escaped) | bleach allow-list + DOMPurify allow-list. |
| F-05 | Local QR for 2FA (no third-party QR) | Completed (prior batch, re-validated) | `backend/app/routers/auth.py`, `frontend/src/components/SettingsModal.tsx` | smoke PASS (data:image/png) | `qrcode[pil]` added. |
| F-08 | Chat cost/abuse throttle + site existence check | Completed | `backend/app/routers/chat.py` | smoke PASS, inline chat POST 200 | 30/300s per user+IP DB window; 429 on excess; 404 for unknown site. |
| F-09 | Settings singleton dedupe | Completed (best-effort) | `backend/app/init_db.py` | compile/import + smoke PASS | Boot-time dedupe keeps lowest-id row, merges non-empty keys; not a DB unique constraint. |
| F-10 | Invite redemption atomic/race-safe | Completed | `backend/app/routers/auth.py` | smoke register/invite flow PASS | Conditional `UPDATE ... WHERE used_by IS NULL AND revoked=false` + rowcount check; no concurrent-load test added. |
| F-11 | Step-up auth for 2FA disable/backup regen | Completed | `backend/app/routers/auth.py`, `backend/app/schemas.py`, `frontend/src/api.ts`, `frontend/src/components/SettingsModal.tsx`, `backend/test_smoke_api.py` | smoke PASS (wrong pw 401, missing code 401, success 200) | Requires password + current TOTP/backup code. |
| F-12 | Chat timestamps ISO + bounded history + ordering | Completed | `backend/app/routers/chat.py` | inline check PASS (`T` in timestamp) | `datetime.now(UTC).isoformat()`; history capped (`CHAT_HISTORY_MAX`, default 200). |
| F-13 | Robust money parsing (monetization capture) | Completed | `backend/app/routers/monetization.py` | inline PASS (`$4,500 /mo`->4500, malformed->0) | No 500 on legacy/bad strings. |
| F-14 | Simulated actions labeled honestly | Completed (targeted) | `backend/app/routers/{monetization,hive,routing,geo,decay,competitors}.py`, `frontend/src/components/AtomizeModal.tsx` | smoke capture PASS; build PASS | Messages now say “simulated/in-app only”; API returns `simulated:true` where applicable. |
| F-15 | Audit log for privileged/sensitive actions | Partially completed | `backend/app/models.py`, `backend/app/audit.py`, `backend/app/routers/{auth,monetization,hive}.py` | inline PASS (audit rows=2 after profile+pw change) | Hooks: register/profile/password/2FA regen-disable/monetization capture/hive transfer. **Missing:** login-fail/success, user CRUD, invites, settings POST, site mutations, all CTBs, viewer/export events. |
| F-16 | Security headers (API + static) | Completed (prior batch) | `backend/app/main.py`, `vercel.json` | code inspection + build/smoke | CSP is conservative (`default-src 'none'`) for API. |
| F-17 | Docs/OpenAPI disabled in prod | Completed (prior batch) | `backend/app/main.py` | code inspection | Env-detected (`VERCEL_ENV/APP_ENV/ENVIRONMENT`). |
| F-18 | Dependency upgrades | Completed (prior batch) | `frontend/package.json`, `frontend/package-lock.json`, `backend/requirements.txt` | `npm audit --omit=dev` 0 vulns; build PASS | axios/dompinify/bleach/qrcode pinned as in diff. |
| F-19 | Rate-limit cleanup / hardening | Partially completed | `backend/app/main.py`, `backend/app/routers/chat.py` | smoke PASS | Stale-row cleanup middleware added; limiter still DB-row/read-modify-write (not atomic/Redis). |
| F-21 | Structured logging / no secret-bearing prints in hot paths | Partially completed | `backend/app/ai_engine.py`, `backend/app/security.py`, `backend/app/main.py`, `backend/app/init_db.py` | compile/smoke PASS | Replaced prints in those files with `logging`. `init_db.py` still contains many demo-seed `print()` lines (non-secret, startup/demo only) — low risk, left to avoid noisy churn. |
| F-22 | `run_coretext.sh` robustness | Completed (minimal) | `run_coretext.sh` | shell syntax not executed end-to-end; file inspected | Broken `.venv` self-heal + portable `python` shim selection. |
| F-23 | CI workflow | Completed (minimal) | `.github/workflows/ci.yml` | YAML created; not run in GitHub Actions here | Runs backend smoke + frontend `npm ci`, `npm audit --omit=dev`, build. |
| F-24 | Frontend 401 clears in-memory state | Completed | `frontend/src/api.ts`, `frontend/src/App.tsx` | build PASS | Dispatches `coretext:auth-invalid`; App resets user/sites/settings. |
| F-26 | Self-profile edit/change password (no admin-only dead-end) | Completed (minimal) | `backend/app/routers/auth.py`, `backend/app/schemas.py`, `frontend/src/api.ts`, `frontend/src/components/UserManagementModal.tsx` | inline PASS; build PASS | Non-owner can PATCH `/auth/me` and POST `/auth/me/password`; owner field/role changes still owner-managed. |
| F-27 | Tailwind scans backend templates | Completed | `frontend/tailwind.config.js` | build PASS | Added `../backend/app/**/*.py` content glob. |
| F-28 | Basic a11y/status semantics | Partially completed | `frontend/src/components/Toast.tsx`, `frontend/src/components/SettingsModal.tsx` | build PASS | Toast has `role=status/aria-live`. Full modal semantics/focus trap still pending. |
| F-29 | Auth timing/enumeration hardening | Partially completed | `backend/app/security.py` | smoke PASS | Dummy hash on missing/disabled user; response bodies already generic. No full constant-time guarantee claimed. |
| F-30 | 2FA replay hardening | Partially completed | `backend/app/security.py` / flow unchanged | smoke PASS | Existing TOTP verify window/backup-code consumption retained; no nonce/jti replay cache added. |
| F-32 | Fernet invalid-key fail-closed | Completed | `backend/app/security.py` | compile PASS | Invalid configured `FERNET_KEY` now raises RuntimeError (no silent plaintext fallback). |
| F-34 | Tracked local DB artifact | Completed | `.gitignore`, git index (`backend/coretext.db` removed from index) | `git ls-files --error-unmatch backend/coretext.db` -> not tracked | Local file may still exist untracked; never commit. |
| F-36 | Docs/env alignment | Partially completed | `backend/.env.example` (prior), this `STATUS.md` | inspection | README/AGENTS not broadly rewritten; `.env.example` contains required keys. |
| F-20/F-25/F-31/F-33/F-35/F-37/F-38(full) | CSP tightening beyond current, preview isolation, key encryption/rotation design, cookie+CSRF migration, Alembic, legacy test cleanup, full hive/cascade semantics | Deferred / Not applicable in this pass | — | — | See “Remaining work”. |

## Detailed implementation log (this pass)

### P0/P1 security + correctness (backend)
- **What was wrong / risk:** 2FA disable/backup regeneration accepted a bare valid session (F-11). Register invite redemption was check-then-act (F-10 race). Chat had no throttle/cap and used fake `"Just Now"` timestamps (F-08/F-12). Monetization parsing crashed on non-normalized money strings (F-13). Simulated CTB actions returned “successfully executed/deployed” language (F-14). Invalid `FERNET_KEY` could fail open to no encryption (F-32). Missing audit trail for sensitive actions (F-15).
- **Root cause:** Missing step-up guard; non-atomic invite update; no rate/history controls in chat; naive string replace/int parse; copy-only response text; broad exception swallowing for Fernet init; no audit model/helper.
- **Changes:**
  - `backend/app/schemas.py`: added Pydantic v2 `field_validator` constraints (role/email normalization, min lengths, score bounds 0..100, message length) and new schemas `TwoFactorStepUpRequest`, `ProfileUpdateRequest`, `PasswordChangeRequest`.
  - `backend/app/security.py`: dummy-hash auth path for missing/disabled users (timing hardening, F-29); invalid configured `FERNET_KEY` now raises (F-32); logger used for dev warning.
  - `backend/app/routers/auth.py`: `_require_step_up()` (password + current TOTP/backup code; backup-code consumption preserved). `/2fa/disable` and `/2fa/backup-codes` now require `TwoFactorStepUpRequest`. Register uses atomic conditional invite redemption (`UPDATE ... WHERE used_by IS NULL AND revoked=false`) and records audit. Added `PATCH /auth/me` and `POST /auth/me/password` (owner-email guard, disposable-email guard for self-change).
  - `backend/app/models.py`: added `DBAuditLog` (`audit_log`).
  - `backend/app/audit.py`: `record()` (same transaction, flush) and `record_safe()` helper.
  - `backend/app/routers/chat.py`: DB-backed per-user/IP throttle, 404 for unknown site, ISO UTC timestamps, bounded history (`CHAT_HISTORY_MAX`), newest-first query then reversed for stable response.
  - `backend/app/routers/monetization.py`: `parse_money/format_money` (regex, safe fallback 0), honest simulated message + `audit.record`.
  - `backend/app/routers/hive.py`: best-effort target-site highlight append (bounded), honest simulated message, audit record.
  - `backend/app/routers/{routing,geo,decay,competitors}.py`: honest simulated messages / `simulated:true`; no fake “live/executed” claims.
  - `backend/app/main.py`: fixed middleware ordering bug introduced during patch (registered cleanup after `app` creation); added best-effort stale rate-limit cleanup middleware.
  - `backend/app/ai_engine.py` / `backend/app/init_db.py`: prints replaced with logging in key paths; settings singleton dedupe helper added.
- **Compatibility notes:** F-11 is a deliberate breaking API change for disable/regen (now require body). Frontend updated in same pass. Existing DBs gain `audit_log` via `create_all()` on boot; no destructive migration.

### Frontend
- `frontend/src/api.ts`: step-up params for disable/regen backup codes; added `updateMyProfile`/`changeMyPassword`; 401 interceptor now dispatches `coretext:auth-invalid`.
- `frontend/src/App.tsx`: listens for auth-invalid event and clears in-memory state.
- `frontend/src/components/SettingsModal.tsx`: step-up password+code inputs for disable/regen.
- `frontend/src/components/UserManagementModal.tsx`: removed hardcoded fallback password `'abcdefgh'`; non-owner self-profile uses `/auth/me` and `/auth/me/password` (prompts for current password when changing password).
- `frontend/src/components/Toast.tsx`: `role="status" aria-live="polite"`.
- `frontend/src/components/AtomizeModal.tsx`: “Mark as prepared (simulated)” + explicit no-webhook note.
- `frontend/tailwind.config.js`: scans `../backend/app/**/*.py` for class names.

### Repo / ops
- `.gitignore`: ignore local sqlite DBs (`backend/coretext.db`, `backend/*.db`); `backend/coretext.db` removed from git index.
- `run_coretext.sh`: broken-venv self-heal and `python` shim selection.
- `.github/workflows/ci.yml`: backend smoke + frontend install/audit/build.

## Validation log

| Command | Result | Notes |
|---|---|---|
| `cd backend && ALLOW_INSECURE_JWT_SECRET=1 /tmp/coretext-fix-venv/bin/python -m py_compile backend/app/*.py backend/app/routers/*.py backend/test_smoke_api.py` | PASS | After fixes. |
| `cd backend && JWT_SECRET=smoke-test-secret-32bytes-minimum!! /tmp/coretext-fix-venv/bin/python test_smoke_api.py` | PASS (57 passed, 0 failed) | Real FastAPI TestClient + isolated SQLite + real init_db. |
| Focused inline Python (TestClient, temp SQLite): profile/pw/chat timestamp/parse_money/schema validation/audit row count | PASS | Output: `profile 200 New Name`, `pw bad 401`, `pw ok 200`, `login new pw 200`, `chat 200`, `ts iso True`, `parse 4500 0 0`, `empty name 422`, `empty chat 422`, `audit rows 2`. |
| `cd frontend && npm run build` | PASS | Vite build succeeded; chunk-size warning only (pre-existing). |
| `cd frontend && npm audit --omit=dev` | PASS | 0 vulnerabilities. |
| `git ls-files --error-unmatch backend/coretext.db` | PASS (confirms untracked) | Returned “did not match any file(s) known to git” after `git rm --cached`. |

**Not run / cannot run here:** GitHub Actions, live Vercel deploy/headers check, Neon migration/state check, real browser/manual UI pass, load/concurrency tests for invite redemption/rate limiter.


## 2026-12-09 pass — additional hardening (supersedes earlier tracker wording where conflicting)

Verified by re-reading live code before editing; items previously described as partial/deferred that are now implemented:

- **F-24 token revocation (was: only frontend 401 reset)** — `DBUser.token_version` added (`models.py` + `init_db` `_migrate_user_2fa_columns` ALTER for existing DBs). `create_access_token` emits `tv` claim; `get_current_user` rejects mismatched `tv` (pre-change tokens read as 0, so password change forces re-login, intended). Bump sites: `POST /auth/me/password` and owner `PATCH /auth/users/{id}` when a password is set. Smoke: old token → 401, re-login → 200.
- **F-20 owner role via API** — `schemas.py` `_ASSIGNABLE_ROLES={"admin","viewer"}` in `UserUpdate`/`InviteGenerateRequest` (+ `UserCreate` validator); `"owner"` → 422. Pinned owner enforced solely by `_ensure_owner` boot. Smoke covers users + invites.
- **F-19 per-account login throttle** — pure check `_acct_rate_exceeded` (scope `login_account`); increments ONLY on failed auth (`_rate_ok` in failure branch), so legitimate successful logins never lock the owner out. NOTE: `DBRateLimit` has no `window_started_at` attribute — uses `last_request_at` (an early version of this helper crashed on login; fixed and re-validated by full smoke).
- **F-19 rate-limit unique index** — `UniqueConstraint("scope","key")` on `DBRateLimit` + boot migration `_migrate_rate_limits` (dedupe keep-max-id, then `CREATE UNIQUE INDEX IF NOT EXISTS`). Best-effort, never blocks boot.
- **F-30 CORS** — `allow_credentials=False`, `allow_headers=["Authorization","Content-Type"]` (Bearer auth, no cookies). Verified in `main.py`.
- **F-25 pool settings** — Postgres engine: `pool_pre_ping=True, pool_recycle=300, pool_size=5, max_overflow=10`. Verified in `database.py`.
- **F-14 portfolio random lifts removed** — `portfolio.recalculate_portfolios` no longer mutates scores (verified: no `randint`); clamps 0..100 and audits `portfolio_recalculate_simulated`.
- **F-21 credential prints removed** — `init_db.py` no longer `print()`s any password (generated owner pw, dev admin creds). Verified: no `print(` remains in `init_db.py`/`portfolio.py`.
- **F-38 site delete** — last-suite guard (400 when count<=1) + `hive_learnings` cascade by site NAME (`origin_site`/`target_site`) + `site_deleted` audit. Smoke: last-suite delete → 400.
- **F-15 audit expansion** — `record` hooks: `user_created/updated/deleted`, `invite_created/revoked`, `site_created/deleted`, `settings_updated` (keys-set names only, never values), `decision_executed_simulated`, `geo_audit_simulated` (`record_safe`), `geo_fix_simulated`, `decay_shield_simulated`, `competitor_intercept_simulated`, `portfolio_recalculate_simulated`; `record_safe` hooks: `login_failed` (+`detail=account_throttled`), `login_2fa_ok/failed`, `login_2fa_backup_code_used` (same-tx `record` before commit for backup consumption). Smoke asserts `audit_log` rows incl. `password_change`.
- **F-27 `prose` no-op fixed** — `ChatTab.tsx` now uses local `.ai-prose` (added to `index.css`) styling the sanitized allow-list; `@tailwindcss/typography` is not installed (verified in `package.json`).
- **F-28 modal a11y (minimal)** — the 5 modals (`SettingsModal`, `UserManagementModal`, `InvitationsModal`, `AddSuiteModal`, `AtomizeModal`) gained `role="dialog" aria-modal="true" aria-label=...` on the fixed-inset overlay and `aria-label="Close dialog"` on the close-X button (where the button matches `onClick={onClose}`). NOT done: focus trap / Escape handling / focus return — still open.
- **F-33/F-22 unused deps removed** — `pydantic-settings`, `requests`, `python-dotenv` dropped from `requirements.txt` after grep confirmed zero imports in `backend/app` + `run.py`. `.python-version` added (`3.12`).
- **F-36 README** — published default credentials removed; env-provisioned wording.
- **F-37 stale `test_api.py`** — deleted (`git rm`). `test_smoke_api.py` is the sole validated suite (now 57 checks).

Validation this pass:
- `py_compile` all backend app+routers+smoke: OK.
- Backend smoke: `=== 57 passed, 0 failed ===` exit 0 (was 47; +10 new checks: F-20×2, F-38, F-24×4, audit×3).
- `cd frontend && npm run build` exit 0 (pre-existing >500kB chunk warning only).
- `npm audit --omit=dev`: 0 vulnerabilities.

Still NOT verified: live Vercel/Neon behavior, GitHub Actions CI run, real-browser modal/chat rendering. Still deferred: tenant isolation, Alembic, cookie+CSRF, LLM-key encryption at rest, atomic Redis limiter, focus-trap a11y (F-28 remainder), bundle splitting (F-37 remainder), full docs refresh.


## 2026-12-09 verification attempt — live Vercel/Neon, GH Actions, browser (honest limits)

Probed this environment before claiming anything:
- `gh`, `vercel`, `neonctl`, Chrome/Chromium/Firefox CLIs, `act`, `actionlint`, Playwright/Puppeteer: **not found** (`which` empty; only Safari.app present, no Chrome.app). No `.vercel/` dir. No `DATABASE_URL`/`VERCEL_*`/`NEON`/`GH_TOKEN` in env. Node v26.13.1 present.
- **Live Vercel/Neon: NOT verified — impossible from here.** No credentials, no CLI, no network path to dashboards. What WAS verified locally (prod-parity, TestClient): with `APP_ENV=production`, `docs_url=None, openapi_url=None` → `/docs`, `/openapi.json`, `/redoc` all **404**, `/health` **200**; security headers present (`nosniff`, `DENY`, CSP `default-src 'none'`); CORS preflight from `evil.example.com` → **400, no allow-origin**, from allowed origin → **200** with `Authorization, Content-Type` and **no credentials header**; `vercel.json` parses, backend `routePrefix=/api`, 1 headers block. Caveat observed: on a fresh DB the rate-limit cleanup middleware logs `no such table: rate_limits` (pre-init) — non-fatal, swallowed, but noisy; prod boot runs `init_database()` first so tables exist.
- **GitHub Actions CI: not run remotely (no gh/token).** `.github/workflows/ci.yml` structure-checked (13/13 PASS: triggers, python 3.12, node 20, `npm ci`, audit, build, smoke step, JWT env, no tabs) and its backend steps **simulated locally**: smoke with CI's own `JWT_SECRET` value → `=== 57 passed, 0 failed ===` exit 0. Frontend CI steps = exactly the `npm ci`/`audit`/`build` already validated (audit 0 vulns, build exit 0). A true run requires pushing/committing first — not authorized/done.
- **Real-browser modal/chat rendering: VERIFIED 2026-12-09 in Brave Browser Nightly (headless via puppeteer-core) — see correction below.** (Original claim 'no browser available' was wrong: Brave Nightly is installed at `/Applications/Brave Browser Nightly.app`; the initial probe only checked for Chrome/Firefox CLIs. Direct `--screenshot` CLI hangs in this headless session (CVDisplayLink/GPU), but puppeteer-core driving the same binary works.) Verified instead in the built bundle: `.ai-prose` present in `dist/assets/*.css`, `prose-invert` count in JS = **0**, `Close dialog` ×5 and `role:"dialog"`/`aria-modal` present in JS. Visual layout, focus behavior, and screen-reader announcement remain unverified until someone opens the app in a real browser.


### Correction/addendum — Brave Nightly real-browser verification (2026-12-09, same session)

Driven via `puppeteer-core` (throwaway harness in `/tmp/brave-smoke`, not committed) against locally-served stack (uvicorn :8765 + built `frontend/dist` with `/api` proxy on :3000), real login as seeded owner:

- Landing renders (title `CoreText Executive OS — Shareholder Asset Compounding Engine`); Sign In → login form; submit (`Enter Command Center`) → dashboard (Morning Briefing, metrics, sidebar) — **screenshot-verified**.
- **Settings modal** (gear button `title="Shareholder Command Preferences"`): `[role="dialog"]` present with `aria-label="CoreText settings"`, `aria-modal="true"`, heading `CORETEXT AUTHENTICATION & POSTURE`; close button `aria-label="Close dialog"` found; **Escape does NOT close it** (no handler — confirms F-28 remainder); Close click closes it. Screenshot shows API-key fields masked as `sk-proj-…`/`sk-ant-…`/`sk-or-…` placeholders (write-only masking works in UI).
- **Chat tab** (Conversational Co-Director): sent `What is our top opportunity right now?` via `Transmit Directive` button; reply rendered in `.ai-prose` (`aiProse:true`, `oldProse:false`, no `.prose-invert`); templated fallback reply (no LLM key configured) displays with heading + body correctly styled. No failed network requests during the run.
- Screenshots: `/tmp/brave-shots/01-landing.png`, `03-after-login.png`, `04-settings-modal.png`, `06-chat-reply.png` (local only, not committed).

Still NOT verified: live Vercel/Neon environment and a remote GitHub Actions run (both need credentials/push). Focus-trap/Escape a11y (F-28 remainder) confirmed still missing in-browser.


## 2026-12-09 Neon live verification (project-scoped API key) — pre-deploy schema confirmed

Using a project-scoped Neon API key (valid; scoped to `calm-shape-15932340` "CoreText", aws-us-east-1, PG18, owner fxinfo24@gmail.com): single `production` branch (`br-ancient-cake-at1gal9c`, ready, pooler host noted), endpoint idle. Read-only SQL:

- **21 tables present; `audit_log` table MISSING** (`UndefinedTable`). `user_settings`=1 row, `sites`=3 rows.
- **`users` columns:** id, email, hashed_password, full_name, role, is_active, created_at, totp_secret, totp_enabled, totp_backup_codes — **`token_version` MISSING** (`UndefinedColumn`, exact error reproduced).
- **`rate_limits` indexes:** pkey + scope/key/id — **no `uq_rate_limits_scope_key`** (expected: new migration).
- **Not yet deployed:** live Vercel `https://coretext-eight.vercel.app` currently returns **500 FUNCTION_INVOCATION_FAILED** on `/api/health` (root SPA 200) — consistent with new code not yet live, OR env/cold-start failure (see below). `coretext.vercel.app` does not exist (404 deployment not found).

⚠️ **This is exactly the `create_all`-won't-add-columns gotcha, and the new code will crash on boot against this DB unless migrations run first:** `init_database()` adds `token_version` via ALTER (in `_migrate_user_2fa_columns`) before queries run, and `create_all` creates `audit_log` — so a **successful cold start self-heals** the schema. But if the function fails before/without that (import error, missing env e.g. short `JWT_SECRET` fail-fast, missing `DATABASE_URL`), every request 500s. The 500 above predates this commit no — see push note: commit `a4a32b0` was pushed this session; Vercel auto-deploy may still be building when probed, or env is missing. **Action:** confirm Vercel env (`JWT_SECRET` ≥32 chars, `DATABASE_URL` = this project's pooled connection, `FERNET_KEY`, `OWNER_PASSWORD`), watch the deployment build + function logs, then re-check `/api/health` and re-run the users/audit queries (expect `token_version` present, `audit_log` exists).

Credentials used were file-only (chmod 600) and temp files deleted after use. **Rotate both Neon keys pasted in chat** (first rejected/invalid; second valid but chat-exposed).

## Remaining work / blockers

| Item | Status | Why remaining / blocker | Next step | Risk | Priority |
|---|---|---|---|---|---|
| True tenant isolation (F-02 analysis intent) | Deferred | Requires product decision + schema (`site.owner_id`/membership) + data migration + endpoint scoping; risky to guess. | Design tenancy model, add Alembic migration, scope all site-scoped queries by ownership/membership, add tests. | High (data exposure) until deployed model chosen | P0/P1 |
| Full audit coverage (F-15) | Partially completed | Many mutations still unaudited (login outcomes, user CRUD, invites, settings POST, CTB actions beyond capture/hive). | Add `audit.record` in those handlers; add tests asserting audit rows. | Medium | P1 |
| Rate limiter atomicity/shared store (F-19) | Partially completed | DB read-modify-write not atomic under concurrency; no Redis. | Use atomic SQL upsert/increment or Redis INCR+TTL; add concurrency test. | Medium on bursty traffic | P1 |
| Alembic migrations (F-35) | Deferred | No migration baseline in repo; risky to bolt on without DB history. | Introduce Alembic with baseline stamped to current schema, then migrate forward. | Medium | P1 |
| Preview/prod data isolation (F-25) | Blocked on Vercel env | Cannot inspect/change Vercel project env here. | Ensure preview deployments use separate DB/secret set; never share prod `DATABASE_URL`. | High | P0 |
| Secret-at-rest for LLM keys / rotation (F-03 residual, F-31) | Deferred | Keys stored plaintext in DB by design today; changing storage needs migration + key-rotation UX. | Encrypt at rest with Fernet/KMS, add rotation/runbook, keep write-only API. | High if DB leaks | P1 |
| Cookie+CSRF session model (F-33) | Deferred | Architectural change; current Bearer model works with CSRF-safe header usage. | Evaluate HttpOnly cookie + CSRF token/double-submit; migrate frontend. | Medium | P2 |
| Full a11y pass (F-28) | Partially completed | Only Toast/minimal labels adjusted. | Add dialog roles/focus trap/keyboard close/labels for all modals and icon-only controls. | Medium | P2 |
| CORS preview regex / tighter allowlist (F-19/F-25 note) | Deferred | Needs exact preview domain policy. | Prefer explicit origins or strict regex for owned Vercel preview domains. | Low/Medium | P2 |
| Legacy `backend/test_api.py` / full docs refresh (F-36/F-37) | Deferred | Avoid deleting potentially referenced script without confirmation; docs need product-owner review. | Either adapt to current contract or remove; align README/AGENTS claims with verified behavior. | Low | P3 |
| Live Vercel/Neon validation | Blocked | No access to live env here. | After deploy: verify headers/docs-disabled/health/login/2FA/settings masking/CORS/rate limit on real domains. | High until verified | P0 |

## Risks / recommendations
- **Do not deploy without env hygiene:** set strong `JWT_SECRET`, `FERNET_KEY`, `OWNER_PASSWORD`, `INITIAL_ADMIN_*`, and separate preview DB. Rotate any keys previously exposed.
- **Simulated CTB actions are now labeled honestly in API/UI** but still mutate local demo state; do not represent them as real integrations.
- **DB migration discipline:** `create_all` + ad-hoc column checks are fragile; move to Alembic before further schema growth.
- **Single shared workspace remains:** until tenancy is implemented, any authenticated user with read access can see shared suite data by design.
- **No destructive git actions taken.** `backend/coretext.db` was untracked from index only; file may remain locally.

## 2026-12-09 Deploy fix verified live (coretext.vercel.app)

- **Backend crash diagnosed and fixed (`b6c9570`):** every `/api/*` route returned Vercel `FUNCTION_INVOCATION_FAILED` (500) while the SPA loaded. Reproduced locally two cold-start causes: (1) bare `postgresql://` resolves to SQLAlchemy's psycopg v3 dialect but only psycopg2-binary is installed (`ModuleNotFoundError: psycopg`); (2) legacy `postgres://` is not a registered SQLAlchemy 2.x dialect (`NoSuchModuleError`). `app/database.py` now normalizes both schemes to `postgresql+psycopg2://`. Also added `https://coretext.vercel.app` to default CORS origins (previous `coretext-eight.vercel.app` domain retired; `CORS_ORIGINS` env still overrides).
- **Post-fix live verification (curl probes):** `/api/health` 200 `{"status":"ok"}`; `/api/docs`, `/api/openapi.json`, `/api/redoc` 404 (prod docs off, F-17); unauthenticated `/api/sites` 401; login probe for a nonexistent user returns generic 401 "Incorrect email or password" — this proves the `users` query including `token_version` runs against Neon, i.e. boot migrations ran; CORS preflight from `https://coretext.vercel.app` 200 with allow-origin, foreign origin rejected (no allow-origin header).
- **Env evidence boundary:** health 200 proves `JWT_SECRET` (>=32 chars) and a valid `DATABASE_URL` are set in Vercel. `FERNET_KEY`, `OWNER_PASSWORD`, `INITIAL_ADMIN_*` and `CORS_ORIGINS` values cannot be read from here; dashboard check still required — see remaining notes. `audit_log` creation should be confirmed with one read-only SQL query.

## 2026-12-09 Vercel CLI pass (linked; production inspects clean)

- **CLI linked:** `vercel@68.9.0` authenticated as `fxinfo24`; project `coretext` linked locally (`.vercel/project.json`, gitignored; `.env.local` holds the OIDC token — never commit). Linking auto-migrated `vercel.json` to the newer `services`/rewrites format on disk; that migration was **reverted to HEAD** (`experimentalServices` + `routePrefix:/api`) because production was already healthy on it and changing deploy routing blind was unnecessary risk. Local `.gitignore` now ignores `.vercel` and `.env.local` only (CLI's broad `.env*` narrowed so tracked `backend/.env.example` still shows in `git status`).
- **Latest production deployment:** `dpl_b8MEzmrNv7uhdAMrjpabcojJJ3hA` (coretext-n7qkctvv1, Ready, aliased to `coretext.vercel.app`); backend function `_svc/backend/index` built OK. Runtime logs (last 30m, Hobby retention) show a clean cold start: `Owner password set from OWNER_PASSWORD env (email: fxinfo24@gmail.com)` — proving `OWNER_EMAIL`/`OWNER_PASSWORD` are set and owner boot ran; no function errors in the window.
- **Production env var names confirmed via `vercel env ls production`** (values Hidden): `OWNER_EMAIL`, `OWNER_PASSWORD`, `FERNET_KEY`, `INITIAL_ADMIN_EMAIL`, `INITIAL_ADMIN_PASSWORD`, `JWT_EXPIRE_MINUTES`, `JWT_SECRET` (Production); `DATABASE_URL` (Production **and Preview** — confirm Preview does not point at the prod Neon DB, per F-25). **`CORS_ORIGINS` is NOT set in Production** — CORS currently works via the code default (`https://coretext.vercel.app` added in `b6c9570`); setting it explicitly in Vercel is still recommended so the env and code default cannot drift. Rechecked live: `/api/health` 200, unauth `/api/sites` 401, `/api/docs` 404, SPA 200.
- **Owner login at coretext.vercel.app: NOT performed by the assistant** — needs the owner password (and a current TOTP code if 2FA is on), which only the user can supply; the dashboard loading after login remains to be confirmed by the user. `audit_log`/`token_version` post-migration state still needs one read-only SQL check with a rotated Neon key (the chat-pasted keys are compromised — rotate before use).
- **Resend / Upstash decision (2026-12-09):** Neither is needed today. Rate limiting is already DB-backed in Neon Postgres (shared across serverless instances, survives restarts; known limit: non-atomic read-modify-write, partly mitigated by the unique index — Redis/Upstash remains a deferred F-19 upgrade only if traffic/concurrency demands it). No email-sending exists in the codebase; Resend becomes relevant only when password-reset / email-verify / scheduled briefing emails are implemented. Both keys pasted in chat must be rotated before any use.

## 2026-12-09 Env remediation (CORS, Preview DB isolation, owner password)

- **`CORS_ORIGINS` set in Production** to `https://coretext.vercel.app` (Vercel Secret type) via CLI; production redeployed (`dpl_Hrur3739FbhMTozGRo8zMZuRXni2`, Ready, aliased). Verified live after redeploy: preflight from prod origin 200 with `allow-origin: https://coretext.vercel.app`, foreign origin 400 (no allow-origin), `/api/health` 200, `/api/docs` 404, unauth `/api/sites` 401.
- **Preview `DATABASE_URL` removed.** It was a single env record covering Production+Preview (Secret values are `[SENSITIVE]`/unreadable via CLI pull, so host-level comparison was impossible — treated as prod-pointing until proven otherwise). `DATABASE_URL` is now Production-only; Preview has no env vars at all. Consequence: Preview deployments will fail DB-backed API calls until a separate preview database (separate Neon branch/database) is provisioned and set for Preview — intentional safe default, never share the prod DB with Preview (F-25).
- **Owner password rotated** at user request (forgotten password for `fxinfo24@gmail.com`): new strong password set as Production `OWNER_PASSWORD` env and applied by `_ensure_owner` on boot (runtime log: `Owner password set from OWNER_PASSWORD env`). The password itself was delivered to the user privately in chat and is deliberately **not recorded here**. Verified live with the new password: `POST /api/auth/login` 200 with `access_token` (`totp_required=false` — 2FA not enabled on this account, token not printed), `GET /api/sites` with that token 200, wrong-password login correctly 401. Note: `OWNER_PASSWORD` is re-applied on every boot, so a UI password change alone will be overwritten on cold start — change the Vercel env value too (or ask for another rotation).

## 2026-12-09 Login lockout (429) diagnosis + fixed-window throttle fix

- **Symptom:** after the password rotation above, the owner saw `Too many login attempts. Slow down and try again shortly.` at `https://coretext.vercel.app/` even in Incognito, while API probes from a different IP logged in fine (200 + token; `/api/sites`, `/api/settings`, `/auth/me` all 200) and a headless-Brave browser repro (fresh profile and stale-token profile) reached the dashboard. Failure was throttling, not credentials or frontend.
- **Root causes (code):** (1) `_rate_ok` was a *sliding* window anchored on `last_ts`, refreshed on every counted hit — spaced retries (e.g. autofill submitting the old password) kept pushing the window forward, so the lockout could extend indefinitely; (2) the per-IP `login` check ran pre-auth, so even successful logins counted toward the 10/300s limit; (3) `_acct_rate_exceeded` read a nonexistent `last_request_at` attribute (column is `last_ts`, epoch float) and therefore always returned False — the per-account throttle was dead code. The quoted message is the per-IP scope (account scope has a different message and never triggered). No `LOGIN_RATE_LIMIT`/`LOGIN_RATE_WINDOW` env is set in Vercel, so defaults 10/300s applied. Immediate user workaround given: stop retrying (each retry extended the lockout), wait 5 quiet minutes or use a phone-hotspot IP, then one manual Incognito login (autofill = old password = failure).
- **Fix:** fixed window anchored on new `rate_limits.window_started_at` (epoch float, nullable; `models.py` + best-effort boot migration in `init_db._migrate_rate_limits` with backfill `= last_ts`). Blocked attempts return False without touching any timestamp, so retries can never extend lockout — unlock is guaranteed ≤300s after window open regardless of clicks. `_acct_rate_exceeded` rewritten on the same anchor (legacy rows fall back to `last_ts`). Successful password checks reset the `login_account` failure row (best-effort). Identical fixed-window patch applied to the duplicated limiter in `routers/chat.py`.
- **Validation:** baseline smoke on unmodified code first (stash) → `=== 57 passed, 0 failed ===`. After fix → `=== 62 passed, 0 failed ===` (5 new checks: account throttle blocks at limit, TestClient IP discovery for row seeding, blocked inside window, unlocks at expiry despite recent hit, success resets counter). Two test-hygiene adjustments were required and made without weakening assertions: section resets now clear both `login` and `login_account` scopes (the brute-force section's 12 failures now legitimately throttle the test owner account), and the probe path commits before the client call with a try/finally cleanup (SQLite lock). `py_compile` OK on all touched files.
- **Live verification (post-redeploy, `c83ed19` / `dpl_H2nGfW1qdaFTh395fWiKi6zMyC1R`):** `/api/health` 200; correct-password login returned 200 with token (`totp_required=false`) twice from a fresh IP; wrong-password login 401; cold-start logs showed `Migrated rate_limits: added column window_started_at` and `Owner password set from OWNER_PASSWORD env (email: fxinfo24@gmail.com)`. User confirmed browser login at `https://coretext.vercel.app/` works (2026-12-09). Password not recorded.
- Production env names now: `CORS_ORIGINS`, `OWNER_EMAIL`, `OWNER_PASSWORD`, `FERNET_KEY`, `INITIAL_ADMIN_EMAIL`, `INITIAL_ADMIN_PASSWORD`, `JWT_EXPIRE_MINUTES`, `JWT_SECRET`, `DATABASE_URL` (all Production-only).
