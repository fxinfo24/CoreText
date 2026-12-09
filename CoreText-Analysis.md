# CoreText Executive OS — End-to-End Codebase Analysis

Repository: `/Volumes/ByteSmith/BuildLab/CoreText` (git `main`, HEAD `370964f`, 48 commits)
Deployment examined: https://coretext-eight.vercel.app
Analysis date: 2026-12-09
Scope: analysis only. No code was written, modified or proposed. Nothing in the repository was changed.

---

# Executive Summary

CoreText is a small, working FastAPI + React/Vite application deployed on Vercel with a Neon Postgres database. It presents itself as an autonomous, multi-tenant "executive OS" for managing website portfolios. In code, it is a single-tenant CRUD dashboard over seeded demo data, plus one real capability: an LLM chat/atomization feature routed through OpenRouter, OpenAI or Anthropic.

The authentication layer received the most engineering attention (bcrypt, JWT, TOTP 2FA with Fernet-encrypted secrets, hashed single-use backup codes, invite-gated signup, owner pinning, a DB-backed rate limiter). Much of that work is competently done. However, the authorization layer around it is nearly absent, and one defect in the token handling defeats 2FA entirely.

The three findings that matter most:

1. **2FA bypass (Critical, confirmed in code).** The short-lived "password OK, 2FA pending" token is signed with the same secret and carries the same `sub` claim as a real session token. The main auth dependency never checks the `totp_pending` flag, so that token works as a full bearer token on every endpoint for five minutes. Knowing the password is enough to get in. `AGENTS.md` states the opposite is true.
2. **Authenticated means authorized (Critical, confirmed).** Only the user-management and invite endpoints check roles. Every other endpoint, including site deletion, decision execution, settings and chat, accepts any logged-in user, including `viewer`. `README.md` and `AGENTS.md` describe viewer as read-only. That is not what the code does.
3. **LLM API keys are readable by every logged-in user (Critical, confirmed).** `GET /settings` returns the single global settings row, including the OpenAI, Anthropic and OpenRouter keys in plaintext, to any authenticated account. Any authenticated user can also overwrite those keys.

Beyond those, there is a stored-XSS sink on the chat tab with unescaped server-side HTML interpolation, the TOTP provisioning URI is sent to a third-party QR service, `/auth/2fa/verify` has no rate limit, and the repository's own docs record that a default-credential admin account existed in production at least once.

The product's "autonomous execution" is simulated. Action buttons either delete a database row, bump a number, or only show a toast. No scheduler, queue, webhook, or external integration exists in the repository. The UI copy ("auto-distributed across all distributions Webhooks", "24/7 autonomous execution") overstates what the code does.

Engineering hygiene is mixed. TypeScript strict mode passes `tsc --noEmit` cleanly. The backend has a 33-check smoke test, which I could not execute (see limits below). There is no CI, no linting, no frontend tests, unpinned Python dependencies, a broken local virtualenv, and a stale second test file.

What I examined and what I could not: see "Review Coverage and Limits" immediately below. I do not claim this review is complete in the sense of every file read line by line.

Severity counts (my classification): Critical 3, High 5, Medium 20, Low 10, Informational 6.

## Review Coverage and Limits

**Read in full, line by line:** `backend/app/main.py`, `database.py`, `models.py`, `schemas.py`, `security.py`, `blocklist.py`, `ai_engine.py`, all files in `backend/app/routers/` (12 files), `backend/run.py`, `backend/requirements.txt`, `backend/test_api.py`, `backend/test_smoke_api.py`, `init_db.py` lines 1–260 and 480–524, `vercel.json`, `run_coretext.sh`, `.gitignore`, `HANDOVER.md`, `AGENTS.md`, `frontend/package.json`, `vite.config.ts`, `tsconfig.json`, `index.html`, `src/main.tsx`, `src/api.ts`, `src/App.tsx`, `ChatTab.tsx`, `Header.tsx`, `Toast.tsx`, `index.css`, `tailwind.config.js`, `UserManagementModal.tsx` (most of it), `InvitationsModal.tsx` (first 90 lines), `SettingsModal.tsx` (lines 1–200 and 300–375), `Login.tsx` (logic section, lines 1–135).

**Scanned by targeted search only, not read line by line:** `init_db.py` lines 260–480 (seed data), the nine tab components other than ChatTab (`BriefingTab`, `StackTab`, `RoutingTab`, `PortfolioTab`, `GeoTab`, `DecayTab`, `MonetizationTab`, `CompetitorsTab`, `HiveTab`), `Landing.tsx`, `AddSuiteModal.tsx` (first 70 lines), `AtomizeModal.tsx` (first 50 lines), `Sidebar.tsx` (first 40 lines), `types.ts` (first 60 lines), the markup half of `Login.tsx` and `SettingsModal.tsx`, `README.md` and `UserGuide.md` (keyword scan for claims). For these, I searched for XSS sinks, storage use, string parsing, error handling, key usage, accessibility attributes and unsupported claims. Defects that live only in rendering markup there could be missed.

**Excluded:** `node_modules/`, `backend/.venv/`, `.git/` object contents, `frontend/dist/` (build output), `__pycache__/`, `package-lock.json`, `.DS_Store` files.

**Checked on the live deployment (unauthenticated, read-only):** response headers, `/api/health`, `/api/` root, `/api/openapi.json`, `/api/docs`, `/api/redoc`, unauthenticated access to `/api/sites`, `/api/settings`, `/api/chat`, and CORS preflights from a foreign and an allowed origin. I did not attempt to log in, forge tokens, or exercise any authenticated endpoint on production.

**Ran locally:** `tsc --noEmit` (clean), `npm audit --omit=dev` (2 high advisories), `npm outdated`, SQLite read-only inspection of the committed `backend/coretext.db`.

**Could not run:** the backend smoke test and the backend itself. `backend/.venv` has a dangling interpreter (its base Python 3.12 no longer exists), and a fresh venv with the system Python 3.15.2 failed to build `cryptography`. The "33/33 pass" claim in the docs is therefore unverified by me.

**Not available to me:** Vercel project settings and environment variables, the Neon database contents, Vercel function logs, GitHub repository visibility (the GitHub API returned 403 from this environment), full git-history secret scanning with a dedicated tool (I only checked committed filenames; `backend/coretext.db` is the only db/env-like file in history).

---

# Repository Overview

| Item | Detail |
|---|---|
| Type | Monorepo: `backend/` (FastAPI) and `frontend/` (React + Vite + TypeScript + Tailwind) |
| Size | ~3.3K lines Python (incl. 380 lines of tests), ~4.7K lines TS/TSX, ~1.1K lines of Markdown docs |
| History | 48 commits on `main`, single branch, remote `github.com/fxinfo24/CoreText` (visibility unknown) |
| Backend runtime | Python; local venv was 3.12; Vercel runtime version is not pinned anywhere in the repo |
| Frontend runtime | React 18.3, Vite 5, Tailwind 3, axios, recharts, lucide-react |
| Database | Neon Postgres in production (`DATABASE_URL`), SQLite fallback locally |
| Hosting | Vercel, auto-deploy from `main`, via `vercel.json` `experimentalServices` |
| External services (outbound) | OpenRouter, OpenAI, Anthropic (LLM); `api.qrserver.com` (QR images); Google Fonts |
| Not present | Background jobs, queues, cron, file uploads, object storage, email, webhooks, Redis, CI, Docker, Alembic migrations, frontend tests, linters |

**Layout**

```
CoreText/
├── backend/
│   ├── run.py                  local entry: init_database() then uvicorn (reload=True, 0.0.0.0:8000)
│   ├── requirements.txt        unpinned (>=) dependencies
│   ├── test_api.py             stale script test (does not match current routes/auth)
│   ├── test_smoke_api.py       TestClient smoke test (claims 33 checks)
│   ├── coretext.db             COMMITTED SQLite file (stale pre-auth schema)
│   └── app/
│       ├── main.py             FastAPI app, lifespan -> init_database(), CORS, router mounting
│       ├── database.py         engine, SessionLocal, get_db, (unused) Base
│       ├── models.py           23 ORM tables, its own declarative Base
│       ├── schemas.py          Pydantic models
│       ├── security.py         JWT, bcrypt, TOTP, Fernet, backup codes, role helpers
│       ├── blocklist.py        ~140 disposable-email domains
│       ├── init_db.py          create_all, ad-hoc ALTER migrations, seeding, owner enforcement
│       ├── ai_engine.py        LLM routing + templated fallbacks
│       └── routers/            auth, sites(+settings), briefing, nervous_system, routing,
│                               portfolio, geo, decay, monetization, competitors, hive, chat
├── frontend/src/
│   ├── App.tsx                 auth gate, all state, all tab data fetching
│   ├── api.ts                  axios client, localStorage token, REST wrappers
│   ├── types.ts
│   └── components/             Header, Sidebar, Login, Landing, modals, 10 tab components
├── vercel.json                 frontend at "/", backend at "/api"
├── run_coretext.sh             local dev launcher
└── README.md, AGENTS.md, HANDOVER.md, UserGuide.md   (implementation_plan.md is gitignored)
```

---

# Architecture and Dependency Map

```
Browser (React SPA, token in localStorage)
   │  axios, baseURL '' -> relative /api/*
   ▼
Vercel edge  ── "/" static (frontend/dist) ──────────────────────────────┐
   │  "/api/*" -> experimentalServices backend (@vercel/python ASGI)      │
   ▼                                                                       │
FastAPI app (app/main.py)                                                 │
   ├─ lifespan: init_db.init_database()  (EVERY cold start)               │
   ├─ CORSMiddleware (env CORS_ORIGINS, credentials=true)                 │
   └─ 12 routers ── SQLAlchemy Session (get_db) ──► Neon Postgres         │
                      │                                                    │
                      └─ ai_engine ──► OpenRouter ► OpenAI ► Anthropic ◄──┘ (sequential fallback)
Frontend also calls: api.qrserver.com (QR), fonts.googleapis.com
```

Module dependencies are shallow and acyclic: routers depend on `database`, `models`, `schemas`, `security`; `portfolio` and `chat` additionally depend on `ai_engine`; `security` depends on `database` and `models`; `init_db` depends on `database`, `models`, `security`. `main.py` imports `Base, engine, SessionLocal` from `database` but uses none of them (the `Base` actually used for `create_all` is the separate one defined in `models.py:6`).

**Third-party Python dependencies** (`requirements.txt`, all unpinned `>=`): fastapi, uvicorn, sqlalchemy, pydantic, pydantic-settings (unused), openai, anthropic, requests (used only by stale `test_api.py`), python-dotenv (never imported, so a local `.env` is never loaded), pyjwt, passlib (unmaintained upstream) with `bcrypt<4.1` pinned as a compatibility workaround, psycopg2-binary, cryptography, pyotp, qrcode (unused; QR is generated by a third party from the frontend).

**Third-party JS dependencies:** axios, react, react-dom, recharts (used in 4 files), lucide-react, plus `clsx` and `tailwind-merge`, which have zero imports. `@tailwindcss/typography` is not installed even though `ChatTab` uses `prose` classes.

---

# End-to-End Execution Flows

## 1. Cold start / bootstrap
Vercel's Python runtime does not run `run.py`, so `main.py:lifespan` calls `init_database()` on every cold start. It: runs `models.Base.metadata.create_all`; inspects `user_settings` and `users` and `ALTER TABLE ... ADD COLUMN` for columns added since first deploy (`init_db.py:113–160`); seeds `admin@coretext.local` with `changeme123` unless `INITIAL_ADMIN_*` env vars are set (`:11–43`); enforces exactly one `owner` (pinned `OWNER_EMAIL`, default a personal Gmail address) and, if `OWNER_PASSWORD` is set, re-hashes and overwrites the owner's password (`:46–110`); and seeds the demo suite if `site_fintech` is missing (`:182–521`). Any exception is printed and swallowed (`main.py:28`), so the app serves traffic with a possibly half-initialized database.

## 2. Login (with optional 2FA)
`POST /auth/login` → `_rate_ok(db, "login", client_ip, 10, 300s)` → normalize email → `authenticate` (query, bcrypt verify) → if `totp_enabled` and no `totp_code`: return `{totp_required, temp_token}` (HS256 JWT, 5 min, `totp_pending: true`) → client calls `POST /auth/2fa/verify` with `temp_token` + code (TOTP with ±1 window, or a backup code that is consumed) → full JWT (24 h, claims `sub`, `email`, `role`). Frontend stores the token in `localStorage` and calls `/auth/me`.

## 3. Registration
`POST /auth/register` → rate limit (5/600s per IP) → require `invite_code` → SHA-256 lookup → reject if missing/revoked/used → disposable-domain check → duplicate email check → password length ≥ 8 → create user with the role stored on the invite (the request-body role is ignored, which is correct) → mark invite used → commit. Frontend then logs in automatically.

## 4. Dashboard boot and tab loading
After `/auth/me`, `App.tsx` calls `/sites` and `/settings`, activates the first site, and fetches data for the active tab only. Switching tabs or sites triggers a fresh fetch; no caching, no cancellation. Data states are typed `any` for most tabs.

## 5. Chat
`POST /chat` → store user message (`timestamp="Just Now"`) → read the single global settings row → `generate_chat_reply(site_name, message, keys, model)` → try OpenRouter, then OpenAI, then Anthropic (30 s each) → on total failure with a key present, return an HTML error block containing the provider error; with no key, return a canned template that interpolates the user's text unescaped → store reply → return all messages for the site ordered by the `timestamp` string. The LLM receives only the site name and the current question (no history, no Layer-3 memory).

## 6. Atomization
`POST /portfolios/atomize` → load portfolio row → LLM call expecting JSON → on any parse failure, silently return a templated blueprint with invented statistics. The `_err` is discarded (`ai_engine.py:230`), so the user cannot tell real from fake output.

## 7. "Click-to-benefit" actions
Execute decision (sets a status string), decay shield (deletes the item, +1 health score), monetization capture (parses revenue strings, adds a hard-coded dollar amount, deletes the recommendation), GEO fix (deletes the audit), trend intercept (deletes the trend), hive transfer (deletes the learning), portfolio recalculate (adds `random.randint` to scores). The GEO "audit" returns a fixed success string. The frontend actions for deploying atomized content, GEO baits, and competitor attacks only show a toast.

## 8. Site create/delete
Create derives `site_id` from a slug of the name, inserts the site plus four scaffold rows. Delete manually removes rows from 15 child tables and the site. Deleting `site_fintech` is not durable because the next cold start reseeds it.

## 9. Settings save
`POST /settings` copies nine fields onto the global row, including the three API keys, in plaintext.

---

# Module-by-Module Analysis

## Backend

**`main.py`** (87 lines). Clean and short. Env-driven CORS with sensible fallback origins, verified live to reject a foreign origin (HTTP 400 on preflight) and allow the app origin. Issues: swallowed init failure (`:28`), `allow_credentials=True` and `allow_headers=["*"]` although auth uses a bearer header and not cookies (`:56–58`), public docs/OpenAPI, `/health` does not touch the database.

**`database.py`**. Minimal engine setup. No `pool_pre_ping`, `pool_recycle`, pool sizing, or SSL guidance for a serverless/Neon target. A second `Base` is declared here and never used.

**`models.py`**. 23 tables. Notable: `DBUser`, `DBInviteCode`, `DBRateLimit`, `DBUserSettings` (plaintext keys, `:60–62`), and 19 domain tables. All monetary, score-like and date-like values are strings (`asset_value`, `monthly_revenue`, `visits`, `rpm`, `created_at`, chat `timestamp`). No `relationship()` definitions, no `ondelete` cascades, no check constraints, no uniqueness on `(scope, key)` in `DBRateLimit`. No ownership or tenant column anywhere except `DBInviteCode.created_by`.

**`schemas.py`**. Reasonable Pydantic models, but nearly no constraints: no `max_length` on chat messages or site fields, `email` is `str` not `EmailStr`, `url` is not validated, scores are unbounded ints, `RegisterRequest.role` is accepted but ignored. `Token`, `TokenData` appear unused.

**`security.py`** (246 lines). Good primitives; two serious defects. Positives: HS256 pinned on decode (`:192, :217`), role is read from the DB not the token, deactivated users are rejected per request, backup codes are bcrypt-hashed and consumed. Defects: the temp token is accepted by `get_current_user` (`:200–225`, finding F-01); `JWT_SECRET` falls back to `"change-me-in-production"` (`:24`) with no startup guard; the Fernet initialization swallows all errors (`:36–42`); there is no key rotation; the owner email default is hard-coded (`:64`).

**`routers/auth.py`** (530 lines). The largest module. Owner-only endpoints are correctly guarded and the owner protections (cannot demote/deactivate/delete) are sound. Issues: unthrottled `/2fa/verify` (`:305`); no step-up auth on `/2fa/disable` and `/2fa/backup-codes`; invite redemption is check-then-act (`:125` → `:157`); client IP taken from `request.client.host` (`:87`); `SessionLocal()` opened and never closed (`:300`); the owner can mint invites and users with role `owner` (`:359, :446`), which `_ensure_owner` demotes at the next cold start.

**`routers/sites.py`**. Site CRUD and settings. Only authentication, no role checks anywhere. Returns keys (F-03). Leaks exception text (`:106`). Manual child-table cascade omits `hive_learnings` (which reference sites by name). Backend permits deleting the last site; only the UI hides the button (`Header.tsx:69`).

**`routers/chat.py`**, **`portfolio.py`**, **`ai_engine.py`**. See flows 5 and 6. `ai_engine` is otherwise tidy: secret redaction in surfaced errors (`_safe_err`), honest "LLM call failed" message when a key exists. But the log line before redaction prints the raw exception, three providers can run in sequence with 30 s timeouts each plus SDK retries, and HTML is assembled with f-strings.

**`routers/routing.py`, `geo.py`, `decay.py`, `monetization.py`, `competitors.py`, `hive.py`, `briefing.py`, `nervous_system.py`**. Thin read/write handlers. Several return raw ORM objects with no `response_model`. List endpoints return `[]` for unknown site IDs while others return 404. Business logic is placeholder (F-13, F-14, F-15).

**`init_db.py`** (524 lines). Idempotent in intent, but with side effects on every cold start (F-09). Migrations are f-string `ALTER TABLE` statements built from constants (not injectable today, but a pattern to avoid). No Alembic.

**`blocklist.py`**. Static ~140-domain list with some duplicates; documented honestly as defense-in-depth only.

## Frontend

**`App.tsx`** (479 lines). Single component owning all state and every handler. Ten handlers have try/catch; several do not (`handleExecuteBriefingDecision` at `:165`, `handleApproveRoutingDecision`, `handleRecalculatePortfolios`, `handleRunGeoAudit`, `handleDeployDecayShield`, `handleInitiateDialogue`, `handleSendChatMessage`). Errors become green success-styled toasts because `Toast` has no error variant.

**`api.ts`**. Clean wrapper. Token in `localStorage` (`:16–24`). The 401 interceptor clears the token but not React state (`:43`), so the UI stays in its "logged-in" state until a reload.

**`ChatTab.tsx`**. XSS sink at `:106`. `setTransmitting(false)` at `:27` is not in a `finally`, so a failed request locks the input permanently (`:22` returns early while `transmitting` is true).

**`SettingsModal.tsx`**. Third-party QR at `:324`. API keys held in component state, which is fine, but they arrive from the server in plaintext.

**`UserManagementModal.tsx`**. Defaults a new user's password to the literal `'abcdefgh'` when the field is blank (`:71`). "Edit My Profile" for non-owners calls an owner-only endpoint and will 403.

**Other components.** Presentational. Zero `aria-*`, zero `role=`, one `alt`, 27 `<label>` elements and zero `htmlFor`.

---

# Data Flow and Persistence

**Inputs.** HTTP JSON bodies validated by Pydantic (shape only), path parameters (unvalidated strings), env vars at import time, and LLM output (unvalidated, rendered as HTML).

**Schema relationships.** `sites.id` is referenced by 14 child tables via FKs (`layer2_niche`, `health_forecasts`, `decision_items`, `content_portfolios`, `geo_engine_visibility`, `geo_baits`, `geo_audits`, `decay_items`, `revenue_attributions`, `monetization_recommendations`, `monetization_radar`, `competitors`, `intercepted_trends`, `morning_briefings`, `chat_messages`). `hive_learnings` references sites only by display-name strings. `users`, `invite_codes`, `rate_limits` and `user_settings` are standalone (no user→site relationship; no `created_by` on sites, chat messages, or settings).

**Transformations.** Almost none. Money is kept as strings like `"$14,250"` and parsed with `replace().int()` only inside the monetization capture handler. Chat timestamps are the literal `"Just Now"`.

**Storage.** All state is in Postgres. The LLM provider keys are stored plaintext in `user_settings`. TOTP secrets are Fernet-encrypted. Passwords, backup codes: bcrypt. Invite codes: SHA-256.

**Migrations.** None formal. `create_all` plus two hand-written reflection-based `ALTER TABLE` helpers. Any future column change on an existing table silently breaks until another helper is written (the repository's own gotcha list documents two prior production outages from this: settings 500 and login 500).

**Committed SQLite file.** `backend/coretext.db` is tracked (introduced in the initial commit). It has an obsolete schema (no `users`, `invite_codes`, `rate_limits` tables; `user_settings` without the OpenRouter columns). I inspected it read-only: 3 sites, 16 decision items, `user_settings` row with empty API keys (length 0), director name "Marcus Vance". No credentials found in it, but it is dead weight and a hazard if a real key is ever saved while running locally against it, because the file is tracked.

**Caching/state.** No server cache. No client cache beyond React state. Re-fetch on every tab switch.

---

# API and Integration Analysis

By my count there are 44 route handlers (28 data/system routes, 16 auth routes). Production exposes them under `/api` via the Vercel route prefix; locally the Vite dev proxy strips `/api`.

| Area | Endpoints | Auth | Role check |
|---|---|---|---|
| System | `GET /`, `GET /health` | none | n/a |
| Auth (public) | `POST /auth/register`, `/auth/login`, `/auth/2fa/verify`, `/auth/logout` | none (register needs invite; verify needs temp token) | n/a |
| Auth (self) | `GET /auth/me`, `POST /auth/2fa/setup`, `/2fa/enable`, `/2fa/backup-codes`, `/2fa/disable` | bearer | none needed |
| Auth (owner) | `GET/POST /auth/users`, `PUT/DELETE /auth/users/{id}`, `GET/POST /auth/invites`, `DELETE /auth/invites/{id}` | bearer | `owner` |
| Sites/settings | `GET/POST /sites`, `GET/DELETE /sites/{id}`, `GET/POST /settings` | bearer | **none** |
| Domain reads | briefing, nervous-system, decisions, portfolios, geo, decay, monetization, competitors, hive, chat history | bearer | **none** |
| Domain actions | decisions/execute, portfolios/recalculate, portfolios/atomize, geo/audit, geo/fix, decay/shield, monetization/capture, competitors/intercept, hive/transfer, chat | bearer | **none** |

**API design observations.** No versioning. Action endpoints are POST with side effects and no idempotency. Response shapes are inconsistent (typed `response_model` on some, raw ORM dicts on others). `detail` is sometimes a string and sometimes a Pydantic list (the frontend handles this with `JSON.stringify`). No pagination anywhere. `POST /settings` behaves as an upsert on a global singleton. The router prefix convention is mixed (`/auth` prefix vs none). The OpenAPI document (35 KB) and Swagger/ReDoc UIs are publicly reachable (HTTP 200 on `/api/openapi.json`, `/api/docs`, `/api/redoc`).

**Live checks.** Unauthenticated `/api/sites`, `/api/settings`, `/api/chat` return 401 as intended. CORS preflight from `https://evil.example` returns 400 with no `Access-Control-Allow-Origin`; from the app origin it returns 200 with the specific origin echoed. `/api/health` returns `{"status":"ok"}` and `/api/` returns an engine/version banner.

**Integrations.** OpenRouter/OpenAI/Anthropic via the OpenAI and Anthropic SDKs with a 30-second timeout. OpenRouter is preferred; the HTTP-Referer is hard-coded to the production domain. The QR service (`api.qrserver.com`) and Google Fonts are called from the browser. No webhooks, no Stripe, no Google Search Console, no email provider, despite README/Landing/UI copy that implies them.

---

# Authentication and Authorization

**What is implemented well**

- bcrypt password hashing via passlib with a 72-byte truncation workaround; minimum length 8.
- JWT HS256 with the algorithm pinned on decode; 24-hour expiry.
- Role and active status are re-read from the database on every request, so deactivating a user takes effect immediately even with a live token.
- Invite-gated registration with SHA-256-hashed, single-use, revocable codes; the raw code appears only once at creation; the role granted comes from the invite and not from the request body.
- Owner pinning by email with guards against demote, deactivate and delete; self-delete blocked.
- TOTP with ±1 step window; secrets Fernet-encrypted at rest; fail-closed (503) if `FERNET_KEY` is absent; 10 single-use bcrypt-hashed backup codes shown once.
- Uniform "Incorrect email or password" error for unknown email and wrong password.
- DB-backed rate limiter on login and register.

**What is wrong** (see findings): the pending-2FA token is a usable session (F-01); no authorization on content, settings or chat (F-02, F-03); `/2fa/verify` unthrottled (F-07); no step-up auth on `/2fa/disable` or backup code regeneration (F-11); no token revocation, no password-change endpoint for non-owners, and the profile-edit UI path 403s (F-24, F-26); insecure fail-open defaults for `JWT_SECRET` and the seeded admin password (F-06); owner password is overwritten from env on every cold start (F-09).

**Role matrix as implemented (not as documented)**

| Capability | viewer | admin | owner |
|---|---|---|---|
| Read all sites and all tabs | yes | yes | yes |
| Create/delete sites | **yes** | yes | yes |
| Execute decisions, shields, captures, intercepts, hive transfers | **yes** | yes | yes |
| Read LLM API keys | **yes** | yes | yes |
| Overwrite LLM API keys / model | **yes** | yes | yes |
| Spend LLM budget via chat/atomize | **yes** | yes | yes |
| Manage users / invites | no | no | yes |

Viewer and admin are functionally identical for everything except nothing. The documented "admin = content only, viewer = read-only" distinction is not enforced by any route.

There is also no tenancy model: all authenticated users see all sites and all chat history. `AGENTS.md` calls the app "multi-tenant"; the code has a single shared workspace.

---

# Security Review

Beyond the findings listed under "Findings by Severity", these are the security-relevant observations by area.

**Transport and headers (live).** HSTS is present (`max-age=63072000; includeSubDomains; preload`, set by Vercel). Absent on both the static site and API: `Content-Security-Policy`, `X-Frame-Options` / `frame-ancestors`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`. The static root also returns `access-control-allow-origin: *`, which is Vercel's default for static assets and harmless for the HTML itself, but worth knowing.

**Secrets handling.** No `.env` or key file is committed; `.gitignore` covers `.env`, `.venv`, `node_modules`, `dist`. I found no hardcoded provider keys in any reviewed file (the only key-shaped string is a deliberately fake `sk-or-REGRESSIONTEST-not-real` in the smoke test). `HANDOVER.md` records that an OpenRouter key was once pasted into a chat session and flagged compromised; that is outside this repository. The default secrets in code (`JWT_SECRET`, `changeme123`) and the one-time owner password printed to logs (`init_db.py:100`) are the real secret-handling gaps. `python-dotenv` is listed but never loaded, so any local `.env` is silently ignored.

**Injection.** SQL: all queries use the ORM or constant-only `text()`; no injectable path found in reviewed code. HTML: see F-04. Prompt injection: user text and site name are interpolated directly into the LLM prompt; output is rendered as HTML.

**Privacy.** The user's email is sent to `api.qrserver.com` inside the otpauth URI along with the TOTP secret (F-05). Google Fonts is loaded from Google's CDN, which discloses visitor IPs to Google. Chat content and site names are sent to third-party LLM providers using the owner's keys. The owner's personal email is hard-coded as a default in code and repeated in README/UserGuide; whether that is exposed publicly depends on repository visibility (unknown).

**Dependency security.** `npm audit --omit=dev` reports two high-severity packages: `axios` (installed 1.18.0; many advisories, fixed in 1.22.0) and `follow-redirects` (1.16.0–1.16.1). Most listed axios advisories target the Node adapter, proxy handling or redirects, which a browser SPA with a fixed same-origin base URL largely does not use, so practical exploitability here is low, but upgrading is cheap. Python dependencies are unpinned and I could not run `pip-audit`.

---

# Performance and Scalability

- **Cold start cost.** Every cold start runs `create_all` (table reflection over 23 tables), two `inspect()` passes, several existence queries, and a bcrypt hash when `OWNER_PASSWORD` is set (~hundreds of ms at default cost). This is on the critical path of the first request after idle, and Vercel's `x-vercel-id` shows the function executing in `iad1` while the edge served from `bom1`; the Neon region relative to `iad1` is unknown (verify).
- **Concurrent cold starts** each run the same seeding/ALTER logic with no advisory lock; races are possible (F-09).
- **LLM calls are synchronous inside the request** and can chain three providers at 30 s each, plus SDK default retries, while holding an open DB session and a worker thread. No `maxDuration` is configured in `vercel.json`. Likely to hit platform timeouts in the worst case (verify against the plan's limit).
- **Chat endpoint returns the entire history** on every POST and every GET; unbounded growth, O(n) per message. Ordering by a constant string makes the order undefined (F-12).
- **Rate-limit table** has one row per distinct key forever (no purge) and no unique constraint, so concurrent first hits can create duplicates (F-19).
- **Backup-code verification** performs up to 10 bcrypt comparisons per attempt (about a couple of seconds of CPU), on an unthrottled endpoint (F-07).
- **No pagination** on any list endpoint. Fine at 3 demo sites; unbounded later.
- **Frontend bundle** is one 747 KB JavaScript file (no code splitting, all ten tabs and recharts loaded eagerly) plus 44 KB CSS. Fonts load via a render-blocking external stylesheet.
- **No caching** of tab data; every tab switch refetches; no request cancellation, so rapid site switching can show a stale response from the previous site.
- **DB connection settings** (no `pool_pre_ping`, default pool size per serverless instance) may exhaust Neon connections under concurrent load; verify against Neon's pooler configuration.

Scalability ceiling: the architecture is fine for single-digit users. It does not scale to real multi-tenant use without adding ownership columns, per-user data scoping, and a job system for the "autonomous" features.

---

# Reliability and Error Handling

- Init failures are swallowed (`main.py:28`); `/health` never checks the database, so a green health check can sit in front of a broken schema.
- Frontend: seven handlers in `App.tsx` have no try/catch (unhandled promise rejections, no user feedback); chat input locks permanently after one failed request (`ChatTab.tsx:22–27`); errors render as green success toasts; the 401 interceptor leaves stale UI state.
- Backend: `create_site` catches everything and returns `500` with the raw exception text (`sites.py:106`); duplicate-create races surface as unhandled integrity errors; `monetization capture` raises `ValueError` (HTTP 500) when a revenue or asset string is not a plain `$1,234` integer, and `POST /sites` accepts arbitrary strings for those fields.
- LLM layer: honest failure surfacing is a strength, but atomization silently falls back to fabricated content on any parse error.
- No retries, no circuit breaker, no idempotency keys, no structured logging, no error tracking, no alerting. Logging is `print()` to Vercel logs only.
- No backup/restore procedure is documented (Neon's own point-in-time recovery may apply; verify).

---

# Testing and Quality

**What exists:** `test_smoke_api.py` (257 lines, claims 33 checks) uses FastAPI's `TestClient` against a throwaway SQLite database and covers: health, `/auth/me` without a token, bad-credential login, owner login, owner-only endpoint 200 vs viewer 403, one monetization capture, chat reply, settings key round-trip, login throttle (10 then 429), and the 2FA lifecycle including backup-code single use and regeneration. This is meaningful coverage of the happy paths it targets. I did not run it.

**What is stale:** `test_api.py` targets `http://localhost:8000/api/...` (`:36, :58`) but the local app mounts routes without the `/api` prefix, and it sends no auth token. It would fail on essentially every call. It also launches `run.py` with `reload=True`.

**Gaps (missing test cases that would have caught findings above):**

- A viewer or admin attempting any write (would expose F-02); a viewer reading `/settings` (F-03).
- The pending 2FA token presented as a bearer token (F-01). The existing test only asserts that login does not return `access_token`.
- Chat/HTML escaping with hostile input (F-04).
- `/2fa/verify` brute-force throttling (F-07).
- Concurrent invite redemption (F-10).
- Registration happy path and invite revocation; user CRUD guard rails; owner demotion on boot with multiple owners.
- Monetization capture with non-integer strings (F-13); `create_site` duplicate/slug edge cases.
- `ai_engine` fallback ordering, JSON-parse fallback, error redaction.
- `init_db` against a Postgres schema (the project's two past outages were Postgres-only migration issues; the test only uses SQLite).
- Client-IP derivation behind Vercel's proxy (F-19).

**Frontend:** no tests, no ESLint, no Prettier, no test runner. `tsc --noEmit` passes cleanly (strict mode on; `noUnusedLocals` disabled; 26 uses of `any`).

**No coverage measurement.** No CI (`.github/` is absent). Quality gates rely entirely on the author running the smoke test and the HANDOVER ledger.

---

# Build, Deployment, and Operations

- **Vercel config** uses `experimentalServices` with a frontend service (Vite, root `/`) and a backend service (`@vercel/python`, prefix `/api`, entrypoint `app/main.py`). It works (verified live), but it depends on an experimental platform feature; behavior or syntax could change.
- **Reproducibility.** `requirements.txt` has no pins or lockfile; no `.python-version`, `runtime.txt`, or `pyproject.toml`; no `engines` in `package.json`. Evidence this matters: my fresh-venv install on Python 3.15.2 failed to build `cryptography`. Production Python version depends on Vercel defaults.
- **Local dev is broken as the repo stands:** `run_coretext.sh` skips venv creation when `.venv` exists, but this `.venv`'s interpreter is gone, so the script fails after the skip. `run.py` binds `0.0.0.0` with `reload=True`.
- **Environments.** One production environment. Whether Vercel preview deployments (from non-`main` branches) receive the production `DATABASE_URL` is unknown; if they do, every preview cold start would run migrations, seeding and the `OWNER_PASSWORD` overwrite against production (verify).
- **Env vars documented:** `JWT_SECRET`, `OWNER_EMAIL`, `DATABASE_URL`, `OWNER_PASSWORD`, `INITIAL_ADMIN_EMAIL/PASSWORD`, `FERNET_KEY`, `CORS_ORIGINS`, `OPENROUTER/OPENAI/ANTHROPIC_API_KEY`, `LOGIN_RATE_LIMIT/WINDOW`, `REGISTER_RATE_LIMIT/WINDOW`, `JWT_EXPIRE_MINUTES`, `JWT_TEMP_EXPIRE_MINUTES`, `TOTP_ISSUER`, `OPENAI_MODEL`, `ANTHROPIC_MODEL`. No `.env.example`. No startup validation that required variables are present and strong.
- **Monitoring/observability:** none beyond Vercel logs.
- **Operations knowledge** lives in `HANDOVER.md` (a long ledger) and `AGENTS.md`, both of which are unusually thorough for a solo project. They are also partly inaccurate (see Technical Debt).

---

# Technical Debt and Maintainability

- **Docs drift** (verified against code): `AGENTS.md` §3 says temp tokens are "only accepted by `/api/auth/2fa/verify`" (false, F-01); README/AGENTS say viewer is read-only and admin is content-only (not enforced); AGENTS calls the app "multi-tenant" (it is not); README's file tree lists `backend/app/limiter.py` (does not exist); HANDOVER and AGENTS list an "in-memory chat throttle" as an open item, but there is no chat throttle of any kind; README says the product "works fully without API keys... deterministic logic", but several outputs are random or templated.
- **Dead/duplicate code:** `database.Base` unused (a second `Base` in `models.py`); unused imports across routers (`schemas`, `HTTPException`, typing names); unused schemas `Token`, `TokenData`; unused packages (`pydantic-settings`, `python-dotenv`, `qrcode`, `clsx`, `tailwind-merge`); `requests` used only by the stale test.
- **Settings flags that do nothing:** `auto_execute_tier1`, `auto_execute_tier2`, `email_briefing_time` are stored and returned but no reviewed code reads them; no email sender or scheduler exists.
- **Ad-hoc migrations** instead of a migration tool; each schema change risks another production outage.
- **Strings for numbers and dates** throughout the data model, forcing fragile parse logic.
- **One 479-line component** owns all frontend state and handlers; tab data typed `any`.
- **Duplicated logic:** the settings-row-to-LLM-keys extraction is copy-pasted in `chat.py` and `portfolio.py`; the 2FA code check (TOTP then backup code) is duplicated between `login` and `tfa_verify`.
- **Hard-coded identity:** default director name "Alexander Vance" in model and schema, avatar text `'AV'` in `ChatTab.tsx`, the owner email default in code.
- **Committed artifacts:** `backend/coretext.db` is tracked.
- **Pattern consistency:** mixed router prefix styles, mixed typed/untyped responses, mixed error-handling approaches. Overall naming and layering are consistent and readable; a new contributor could navigate this in an hour.

---

# Findings by Severity

Status key: **Confirmed** = directly supported by code or live probe. **Likely** = strongly suggested, needs environment verification. Evidence cites file:line from the reviewed working tree.

## CRITICAL

### F-01 — 2FA bypass: pending-login token is accepted as a full session token
**Status:** Confirmed by code reading (not exercised against any running instance).
**Location:** `backend/app/security.py:178–190` (`create_temp_token`), `:200–225` (`get_current_user`); consumed at `routers/auth.py:170–180`.
**What it does:** After a correct password on a 2FA-enabled account, `/auth/login` returns a temp token containing `sub` (user id), `email`, `totp_pending: true`, 5-minute expiry, signed with the same `JWT_SECRET` and algorithm as real tokens. `get_current_user` decodes the bearer token, reads `sub`, loads the user, and returns. It never inspects `totp_pending`. The only code that checks `totp_pending` is `decode_temp_token` (`:193`), used only by `/2fa/verify`.
**Why it matters:** The second factor can be skipped completely. Role is loaded from the database by `sub`, so a pending token for the owner account grants owner privileges.
**Evidence:** The `get_current_user` body (`:217–224`) validates signature/expiry and `sub` only. `AGENTS.md` §3 claims the opposite ("only accepted by `/api/auth/2fa/verify`"). The smoke test (`test_smoke_api.py`, 2FA section) asserts login returns `totp_required` and no `access_token`, but never presents the temp token to a protected route.
**Impact:** Anyone with the password of a 2FA-protected account gets 5-minute (renewable by logging in again, subject to the login rate limit) full access, including `/auth/2fa/disable`, user management for the owner, and reading API keys. 2FA provides no protection against password compromise, which is its entire purpose.
**Remediation (conceptual):** Make pending tokens structurally unusable as sessions: give them a distinct audience/type claim and have the shared auth dependency reject any token carrying it (allow-list the real session type rather than deny-list the pending one). Add a regression test that presents a pending token to a protected route and expects 401. Consider making pending tokens single-use. Correct `AGENTS.md`.

### F-02 — No authorization on content, settings, or chat endpoints; viewers have full write access
**Status:** Confirmed.
**Location:** All routers except `auth.py`; `grep` shows `require_role` is used only at `routers/auth.py:339–498`. Example: `sites.py:24` (create), `:109` (delete), `:142` (settings write); `routing.py:28`; `decay.py:16`; `monetization.py:24`; `geo.py:27, 32`; `competitors.py:22`; `hive.py:15`; `portfolio.py:18, 35`; `chat.py:18`.
**What it does:** Each handler depends on `get_current_user` only. Any authenticated account, including one created from a `viewer` invite, can create and delete sites (with all child data), change global settings, trigger every "action", and call the paid LLM.
**Why it matters:** The documented RBAC (viewer read-only, admin content-only) is not implemented. The UI hides only the owner-only buttons (`Header.tsx:149`); add/delete suite and settings buttons are visible to everyone (delete is shown when `sites.length > 1`, `Header.tsx:69`).
**Evidence:** `require_role` usage grep; `UserManagementModal`/`Header` gating limited to owner; `HANDOVER.md` records an RBAC test (owner/admin only) but no viewer-write test.
**Impact:** Any invited viewer can permanently delete all sites, alter financial figures shown to shareholders, and exhaust the LLM budget. Also no per-site isolation: all users see all data.
**Remediation (conceptual):** Define which role may do what per endpoint (read vs mutate vs settings vs LLM), enforce it centrally with the existing `require_role` dependency (default-deny for mutations), decide whether the product is truly multi-tenant and if so add an ownership/membership relation and scope every query, and add negative authorization tests for each role on every mutating route.

### F-03 — LLM API keys are returned to all authenticated users, stored in plaintext, and writable by any user
**Status:** Confirmed.
**Location:** `routers/sites.py:135–140` (GET returns the ORM row through `response_model=UserSettings`, which includes the three key fields, `schemas.py` `UserSettings`); `:142–` (POST writes them); `models.py:60–62` (plaintext `String` columns); frontend `App.tsx` boot loads settings for every user.
**What it does:** A single global `user_settings` row holds the OpenAI, Anthropic and OpenRouter keys. Any logged-in user receives them verbatim on `GET /settings` and can replace them.
**Why it matters:** The keys are the only high-value third-party credentials in the system, and the lowest privilege tier can read them. An attacker who replaces the OpenRouter key with their own receives every prompt the app sends (business data about the owner's sites) in their provider dashboard. Plaintext at rest also means a database leak or an XSS exposes them directly. Fernet is already integrated for TOTP but not used here.
**Evidence:** `sites.py:135–140`; `chat.py:33–37`, `portfolio.py:40–44` read the same row; `test_smoke_api.py` asserts `GET /settings` returns the saved `openrouter_api_key` unmasked (it is treated as a feature).
**Impact:** Credential disclosure to every account; financial abuse; prompt/data exfiltration. `HANDOVER.md` records that a second real account (`newuser@realmail.com`) existed at one point and was later deleted, so if any non-owner account ever existed, treat keys that were saved in that period as potentially exposed.
**Remediation (conceptual):** Never return secret values from a read endpoint (return only "configured / last 4" metadata); restrict writing to the owner; encrypt at rest or, better, source provider keys from environment variables and remove them from the database; rotate any key that has been stored since non-owner accounts existed.

## HIGH

### F-04 — Stored XSS sink on the chat tab fed by unescaped server-side HTML
**Status:** Confirmed sink and unescaped sources; production exploitability depends on configuration and LLM behavior (Likely).
**Location:** Sink `frontend/src/components/tabs/ChatTab.tsx:106` (`dangerouslySetInnerHTML={{ __html: msg.text }}`). Sources `backend/app/ai_engine.py`: failure block interpolates `{llm_model}` and `{err_detail}` (≈`:143–155`, `:150`); templated reply interpolates `{user_query}` and `{site_name}` raw (`:212` and the other templates); LLM output returned as-is (`:129–140`). Messages are shared per site (`chat.py:14, 59`) and stored in the DB.
**What it does:** AI messages are inserted into the DOM as raw HTML with no sanitizer. The backend builds HTML with f-strings from user-controlled data (message text, site name, model slug) and from model output, and the system prompt explicitly requests HTML.
**Why it matters:** Any content that reaches those paths executes in every user's browser who opens that site's chat, including the owner. The session token lives in `localStorage` (`api.ts:16–24`), and `GET /settings` returns API keys (F-03), so a script can steal both. Combined with F-02, a viewer can set `llm_model` (via `POST /settings`) to an HTML payload and trigger the failure path, or set a site name, or (when no key is configured) submit a payload as the chat text.
**Evidence:** Lines above; no sanitization library in `package.json`; no CSP header (F-16).
**Impact:** Account takeover of the owner, key theft, arbitrary actions as the victim.
**Remediation (conceptual):** Treat all assistant output as untrusted: render through a strict allow-list sanitizer or switch to plain text/limited Markdown; escape every interpolated value in server-built HTML (or stop building HTML on the server); add a restrictive CSP; remove the model slug and provider error from HTML context. Add a test with hostile input.

### F-05 — TOTP shared secret and account email sent to a third-party QR service
**Status:** Confirmed.
**Location:** `frontend/src/components/SettingsModal.tsx:324` — the `<img src>` is `https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=<encoded otpauth URI>`.
**What it does:** The `otpauth://` URI contains the base32 TOTP secret and the user's email. The browser sends it to an external host in a URL.
**Why it matters:** The secret that makes 2FA meaningful is disclosed to a third party, appears in its logs and potentially in referrers/proxies, and creates a runtime dependency on that service. `qrcode` is already in `requirements.txt` but unused.
**Impact:** A compromise or logging at the third party enables generation of valid codes for any account enrolled this way (still requires the password, but defeats the second factor's independence).
**Remediation (conceptual):** Generate the QR locally (server-side with the already-installed library, or a client-side library) so the secret never leaves the origin. Consider re-enrolling any account that already enabled 2FA this way.

### F-06 — Fail-open secret and credential defaults
**Status:** Confirmed in code; production impact is **Likely, requires environment verification**.
**Location:** `security.py:24` (`JWT_SECRET` default `"change-me-in-production"`); `init_db.py:23–24` (`admin@coretext.local` / `changeme123`) re-seeded whenever that email is absent; README documents these credentials (`README.md:163`).
**What it does:** If `JWT_SECRET` is unset in Vercel, tokens are signed with a public default. The seeded admin is recreated on every cold start unless `INITIAL_ADMIN_EMAIL` is set. `HANDOVER.md` (2026-08-28 entries) records that the owner deleted the fallback admin once; that deletion does not survive the next cold start unless env vars were set, since `_seed_admin` checks only for the email's existence.
**Why it matters:** Either condition gives full control. Because of F-02, even the "content admin" role is as powerful as any user, and because of F-03 it can read the keys.
**Impact:** Unauthenticated takeover if `JWT_SECRET` is unset (forge any user's token, including owner by `sub`); authenticated takeover via documented default credentials if `INITIAL_ADMIN_*` are unset.
**Remediation (conceptual):** Refuse to start (or refuse to serve auth) when `JWT_SECRET` is missing, default, or short; do not seed any account with a built-in password in production; delete the default credentials from the docs; verify on the live Neon database whether `admin@coretext.local` exists, and in Vercel whether `JWT_SECRET` and `INITIAL_ADMIN_*` are set.

### F-07 — `/auth/2fa/verify` has no rate limit; temp token is reusable; backup-code check is CPU-expensive
**Status:** Confirmed (no `_rate_ok` call in `tfa_verify`, `auth.py:305–330`).
**What it does:** The first-factor login is throttled (10 per 300 s per IP), but each issued temp token gives five minutes of unlimited code guesses. Codes are 6 digits with a ±1 window (3 valid values of 1,000,000 at any instant). Each attempt also falls through to bcrypt comparison against up to 10 stored backup-code hashes.
**Why it matters:** Online guessing against the second factor is practical at modest request rates; the bcrypt fall-through lets an attacker burn serverless CPU cheaply.
**Impact:** Probabilistic 2FA brute force (partly moot given F-01); denial-of-service/cost amplification.
**Remediation (conceptual):** Throttle verification per account and per token with a small attempt counter, invalidate the temp token after a few failures and after first success, and bound the work done per attempt.

### F-08 — Unthrottled, any-user access to paid LLM calls with long synchronous call chains
**Status:** Confirmed no throttle or budget; timeout impact **Likely** (verify against plan limits).
**Location:** `routers/chat.py:17–60`, `portfolio.py:34–54`, `ai_engine.py:95–127` (sequence OpenRouter → OpenAI → Anthropic, `timeout=30` at `:49, :70, :87`), no `maxDuration` in `vercel.json`.
**What it does:** Any authenticated user can send unlimited chat/atomize requests using the owner's keys. A failing provider chain can take 90 s or more (plus SDK retries) while a DB session and worker thread are held. `message` has no length limit (`schemas.ChatRequest`).
**Why it matters:** Direct cost exposure (documented free-tier 20 RPM suggests the owner already runs a rate-limited key) and a denial-of-service lever on a small serverless deployment.
**Remediation (conceptual):** Role-gate LLM features, add per-user and global rate/budget limits and input length caps, shorten and cap total provider time, release DB sessions before network calls, and consider moving long calls to an asynchronous job.

## MEDIUM

### F-09 — Every cold start re-runs bootstrap with side effects on live data
**Status:** Confirmed. **Location:** `main.py:21–30`, `init_db.py:46–110, 163–200`.
Effects: `OWNER_PASSWORD` is re-hashed and overwrites the owner's password on every boot (`:106–110`), silently reverting any password the owner changed through the UI; the demo site `site_fintech` is reseeded whenever missing (`:182–200`), so deleting it is not durable, and the reseed block inserts another `DBUserSettings` row (`:195`) while all readers use an unordered `.first()` (`sites.py:136, 143`, `chat.py:33`, `portfolio.py:40`), so which row is "the" settings row becomes undefined; concurrent cold starts race on seeding with errors swallowed at `main.py:28`; failures leave a half-initialized app serving traffic; bcrypt work and schema reflection add cold-start latency.
**Remediation:** Separate one-time provisioning from request-time startup (a migration/seed step run at deploy), make seeding explicit and opt-in, enforce a single settings row at the schema level, and make startup fail loudly (or health report unhealthy) when bootstrap fails.

### F-10 — Invite code single-use is check-then-act (race)
**Status:** Likely (code path confirmed; not exercised). **Location:** `auth.py:125` (read `used_by`), `:157` (set `used_by`), commit at `:158–160`.
Two concurrent registrations with the same code can both pass the check before either commits, creating two accounts from one code. The email uniqueness check is likewise application-level, with the DB constraint turning a race into an unhandled 500.
**Remediation:** Make redemption an atomic conditional update and handle constraint violations as client errors.

### F-11 — Sensitive account actions lack step-up authentication
**Status:** Confirmed. **Location:** `auth.py:290` (`/2fa/disable`), `:~265` (`/2fa/backup-codes`).
Disabling 2FA or regenerating backup codes needs only a valid bearer token (and via F-01, only a password). Combined with no self-service password change and no session revocation (F-24), a stolen or pending token can silently strip protections. **Remediation:** Require the current password or a fresh TOTP code for these actions and for role/credential changes.

### F-12 — Chat history ordering is undefined; chat is single-turn; "Layer-3 memory" is not used
**Status:** Confirmed. **Location:** `chat.py:28, 53` (`timestamp="Just Now"` for every message), ordering by that string at `:14, :59`; `ai_engine.py:136` prompt contains only site name and the single question.
Messages with identical timestamps have no defined order in Postgres; the local DB already shows two "Just Now" rows. The LLM sees no prior turns, no site posture, no `layer3_memory`, contradicting the README claim of "full Layer 3 memory access". **Remediation:** Store real timestamps (and an ordering key), pass bounded history and the site context to the model, cap history returned.

### F-13 — Monetization capture parses currency strings and uses hard-coded rules
**Status:** Confirmed. **Location:** `monetization.py:33–46`.
`int(site.monthly_revenue.replace("$","").replace(",",""))` raises for values like `$1,200.50` or `N/A`, which `POST /sites` accepts (`schemas.SiteCreate` has no validation); the dollar gain is chosen by substring-matching `"149"` or `"300"` in recommendation text; asset value is incremented by a fixed 36× multiple. **Impact:** HTTP 500s and arbitrary changes to shareholder-facing financial figures. **Remediation:** Store money as numeric types with currency, validate at the boundary, and derive impacts from structured recommendation data.

### F-14 — Simulated outcomes are presented as real actions
**Status:** Confirmed. **Location:** `geo.py:29` (fixed "Flawless schema alignment" message), `portfolio.py:21–26` (`random.randint` score "lifts"), `decay.py:25–27` (+1 health), `App.tsx:204–206` (atomized content "auto-distributed across all distributions Webhooks" is only a toast), the `onDeployBait` / `onDeployAttack` / `onQueueOpportunity` toasts, `ai_engine.py:255–290` (invented figures in templates), `Landing.tsx:70` ("24/7 Autonomous execution").
Nothing is deployed, distributed, audited, or executed anywhere. **Why it matters:** Users can make real business decisions (and shareholders can be shown figures) based on results the system fabricated, and the atomization fallback is indistinguishable from real model output. **Remediation:** Label simulated functionality clearly in UI and docs, or implement it; always mark template/fallback output as such; remove random mutation of stored scores.

### F-15 — Action endpoints are destructive and unaudited
**Status:** Confirmed. **Location:** `decay.py:23`, `geo.py:37`, `competitors.py:28`, `hive.py:23`, `monetization.py:50` delete the records they "act on"; `sites.py:109–130` cascades deletes; no audit/event table exists.
There is no record of who executed or deleted what, no undo, no soft delete, and no log of login, role-change, invite or settings events. **Remediation:** Add an append-only audit trail for security- and business-relevant events, prefer status transitions or soft deletes over row deletion, and consider confirmation steps for bulk deletes.

### F-16 — Missing browser security headers
**Status:** Confirmed live. No `Content-Security-Policy`, `X-Frame-Options`/`frame-ancestors`, `X-Content-Type-Options`, `Referrer-Policy`, or `Permissions-Policy` on the SPA or API responses. The app can be framed (clickjacking of the delete/execute buttons) and has no XSS backstop. **Remediation:** Configure headers at the platform level; start with a CSP that allows only the app origin and the specific external hosts actually needed.

### F-17 — API schema and documentation publicly exposed
**Status:** Confirmed live (HTTP 200 for `/api/openapi.json` at 35 KB, `/api/docs`, `/api/redoc`); `/api/` returns an engine/version banner. Aids reconnaissance, including the owner-only route inventory. **Remediation:** Disable or protect docs in production.

### F-18 — Vulnerable front-end dependencies reported by npm audit
**Status:** Confirmed by `npm audit` today. `axios` 1.18.0 (≥1.0.0 <1.19.0 range flagged; fixed in 1.22.0 per `npm outdated`) and `follow-redirects` 1.16.0–1.16.1; both "high". Practical exploitability in a same-origin browser SPA is low (most findings are Node-adapter/proxy/redirect related), so I rate impact Medium. **Remediation:** Upgrade within the allowed range; re-run audit; consider an automated dependency update process.

### F-19 — Rate limiter correctness and IP derivation
**Status:** Limiter flaws confirmed in code; IP-derivation impact **Likely, requires verification on Vercel**.
**Location:** `auth.py:60–84` (`_rate_ok`), `:87–88` (`_client_ip`), `models.py:44–52` (`DBRateLimit`).
`_client_ip` uses `request.client.host` only. Behind Vercel's proxy this may be the proxy's address rather than the visitor's, which would make all users share one counter (a few failed logins anywhere lock everyone out of login for the window) or make per-visitor limiting ineffective. The table has no unique constraint on `(scope, key)` (concurrent first hits can create duplicates; `.first()` then picks arbitrarily), the read-modify-write is not atomic, every attempt (including successful logins) is counted, there is no per-account throttle, and rows are never purged. **Remediation:** Verify what the deployed runtime reports as client address and use the platform's trusted forwarded header when appropriate; make the counter atomic and unique; add per-account throttling and cleanup.

### F-20 — Input validation is shape-only
**Status:** Confirmed. `schemas.py`: no max lengths (chat message, site name, niche, url), `email: str` not a validated email on login/register/user create (`:LoginRequest`, `RegisterRequest`), `url` not checked, scores unbounded, `RegisterRequest.role` accepted and ignored, `InviteGenerateRequest.role` and user role may be `owner`. `POST /sites` slug logic can yield `site_` for names with no alphanumerics and can collide across names. **Remediation:** Constrain every field at the schema boundary and decide whether `owner` can be assigned by API at all (the boot-time demotion will undo it anyway, F-09).

### F-21 — Error and log hygiene
**Status:** Confirmed. `sites.py:106` returns raw exception text to the client; `ai_engine.py` logs the unredacted exception before applying `_safe_err` to the user-visible copy; `init_db.py:100` prints a freshly generated owner password to logs, and `:38–41` prints default admin credentials. All logging is `print()` with no structure, levels, or request IDs. **Remediation:** Return generic errors with a correlation ID, redact before logging, never log credentials, adopt structured logging.

### F-22 — Build reproducibility and local-dev breakage
**Status:** Confirmed (observed). Unpinned Python dependencies and no runtime pin; dangling `backend/.venv` (base Python 3.12 missing); `run_coretext.sh` skips recreation when `.venv` exists so it fails; fresh install on the machine's only Python (3.15.2) failed building `cryptography`; `python-dotenv` unused so `.env` is never loaded; no `.env.example`. **Remediation:** Pin versions and the Python runtime, add a lockfile, fix the launcher to verify the venv interpreter, add an example env file.

### F-23 — No CI, lint, frontend tests, or coverage; one test file is stale
**Status:** Confirmed. See "Testing and Quality". The deployment pipeline (push to `main` auto-deploys) has no automated gate. `test_api.py` is broken against current routes/auth. **Remediation:** Add a CI workflow that runs the backend smoke test, type-check and build, and a dependency audit, and gate deployment on it; retire or repair `test_api.py`; add negative authorization tests.

### F-24 — Session design: localStorage token, 24 h lifetime, no revocation, stale-UI on 401, no self password change
**Status:** Confirmed. `api.ts:16–24` (localStorage); `security.py:25` (24 h default); `logout` is a no-op (`auth.py:~334`); a password change or role change does not invalidate issued tokens (role/active are re-read per request, but a changed password does not log other sessions out); the 401 interceptor (`api.ts:43`) clears storage only, leaving `currentUser` set. Non-owner accounts have no endpoint to change their own password. **Remediation:** Shorter-lived tokens with refresh or a revocation/version claim, an HttpOnly cookie transport if feasible, a self-service password change that requires the current password, and a global 401 handler that resets app state.

### F-25 — Serverless database configuration and preview-environment exposure
**Status:** Likely, requires verification. No pooling options in `database.py:18`; Neon pooler/SSL requirements unknown; if preview deployments inherit the production `DATABASE_URL`, each preview cold start mutates production (migrations, seeding, `OWNER_PASSWORD` overwrite).

### F-26 — "Edit My Profile" cannot work for non-owners; UI/permission mismatches
**Status:** Confirmed. `UserManagementModal.tsx:196–200` exposes "Edit My Profile" to admin/viewer, but `PUT /auth/users/{id}` requires `owner` (`auth.py:374`), so the request returns 403. Also, a blank password on "Add User" silently becomes `abcdefgh` (`:71`), a predictable credential created from the UI.

### F-27 — Styling of server-built HTML likely incomplete
**Status:** Likely, requires visual verification. The assistant and template HTML use Tailwind class names, but Tailwind generates only classes found in `./src/**` at build time; the backend templates live outside that glob and LLM-chosen classes are arbitrary. `@tailwindcss/typography` is not installed, so `prose prose-invert` (`ChatTab.tsx:106`) is a no-op. Expect partially unstyled replies.

### F-28 — Accessibility
**Status:** Confirmed counts across `frontend/src`: 0 `aria-*` attributes, 0 `role=`, 1 `alt`, 0 `htmlFor` against 27 `<label>` elements (labels are siblings of inputs, so inputs lack programmatic names), 57 buttons (icon-only buttons rely on `title`). Modals have no `role="dialog"`, `aria-modal`, focus management, or Escape handling; the toast has no `aria-live` region and cannot express errors; there is no `prefers-reduced-motion` handling for the constant `animate-ping`/`animate-pulse` effects; widespread 10px text on dark backgrounds is likely to fall short of contrast guidelines (not measured). These would fail common WCAG 2.1 AA checks (1.3.1, 3.3.2, 4.1.2, 2.2.2, 1.4.3 likely).

## LOW

- **F-29 — User enumeration via timing and a reachable duplicate-email path.** `authenticate` returns before bcrypt when the email is unknown (`security.py:110–117`); registration reveals "email already exists" after a valid invite check.
- **F-30 — CORS posture broader than necessary.** `allow_credentials=True` with `allow_headers=["*"]` (`main.py:56–58`) though no cookies are used.
- **F-31 — Leaked DB session.** `tfa_disable` opens `SessionLocal()` inline and never closes it (`auth.py:300`); the AGENTS "SQLite staleness" gotcha may be a symptom of this pattern.
- **F-32 — Fernet misconfiguration is silent; no rotation.** Any exception while building the Fernet object is swallowed and later reported as "missing FERNET_KEY" (`security.py:36–42`); rotating the key would make every stored TOTP secret undecryptable with no multi-key support.
- **F-33 — Dead code and unused dependencies** (see Technical Debt), including a second `Base`, unused schemas, and five unused packages.
- **F-34 — Committed, obsolete SQLite database** (`backend/coretext.db`).
- **F-35 — Personal owner email hard-coded as a default** in `security.py:64`, README, UserGuide, AGENTS.
- **F-36 — Documentation inaccuracies** listed under Technical Debt; they actively mislead (especially the RBAC and temp-token claims).
- **F-37 — Frontend delivery weight:** single 747 KB bundle, no code splitting, render-blocking external font CSS.
- **F-38 — Referential gaps:** `hive_learnings` not cleaned on site delete and keyed by names; the backend allows deleting the last remaining site; no cascades defined at the schema level.

## INFORMATIONAL

- **I-01** `vercel.json` relies on `experimentalServices`; works today, platform-risk tomorrow.
- **I-02** GitHub repository visibility is unknown to me. If public, the README-documented default credentials and owner email are public.
- **I-03** `implementation_plan.md` is gitignored and describes a different, Google-OAuth-based design than what exists; do not treat it as documentation of the current system.
- **I-04** `auto_execute_*` and `email_briefing_time` settings are stored but unused.
- **I-05** No background jobs, uploads, file storage, or caches exist; those review areas have nothing to report.
- **I-06** The Vercel function executes in `iad1` (from `x-vercel-id`) while the observer's edge was `bom1`; confirm the database region is co-located with the function.

---

# Architectural Strengths and Areas That Appear Correct

- **Clean layering.** Routers → ORM → schemas; one concern per router; the entire backend is navigable in an hour.
- **Auth primitives are well chosen** and mostly well implemented: bcrypt, pinned JWT algorithm, per-request DB role/active lookup, Fernet-encrypted TOTP, hashed single-use backup codes, SHA-256 invite hashing with show-once raw codes, invite-supplied roles that ignore the request body, owner protection guards, and uniform login error messages.
- **Fail-closed 2FA setup** when `FERNET_KEY` is absent (no plaintext fallback).
- **Honest LLM failure UX with secret redaction** in surfaced errors; graceful template fallback.
- **CORS is env-driven and verified live** to reject a foreign origin and echo the allowed one; unauthenticated API access returns 401; HSTS with preload is active.
- **No committed secrets** found in reviewed files; sensible `.gitignore`.
- **Type safety on the frontend:** strict TypeScript, clean `tsc --noEmit`, centralized API client, no stray `fetch`/`axios` outside `api.ts`.
- **Idempotent-by-intent bootstrap** with reflection-based, dialect-portable column migrations and documented owner-precedence bug fixes.
- **A real regression test culture for auth** (smoke test covering throttling, 2FA lifecycle, settings persistence) and an unusually detailed change ledger in `HANDOVER.md`.
- **Parameterized data access** throughout; no SQL injection path found in reviewed code.

---

# Recommended Priorities

**Do first (hours):**
1. Close F-01: make pending-2FA tokens unusable as sessions; add the regression test. Until fixed, treat 2FA as not protecting against password compromise.
2. Verify production configuration for F-06: confirm `JWT_SECRET` is set to a strong unique value, `INITIAL_ADMIN_EMAIL/PASSWORD` are set, and `admin@coretext.local` with the default password does not exist in Neon. Change anything uncertain.
3. Stop returning API keys from `GET /settings` and restrict `POST /settings` to the owner (F-03); rotate the OpenRouter/OpenAI/Anthropic keys that have been stored since any non-owner account existed.

**Next (days):**
4. Implement real authorization (F-02): per-endpoint role policy with default-deny for mutations, plus negative tests for each role. Decide on single-tenant vs multi-tenant explicitly.
5. Neutralize the XSS sink (F-04) and add a CSP and other headers (F-16).
6. Generate the 2FA QR locally (F-05); throttle `/2fa/verify` and fix limiter IP/atomicity (F-07, F-19).
7. Rate-limit and role-gate LLM endpoints and cap input sizes (F-08, F-20).
8. Add CI running the smoke test, type check, build, and dependency audit; pin Python dependencies and runtime; fix the local venv/launcher (F-22, F-23).

**Then (weeks):**
9. Move bootstrap/seed/migration out of request-time startup; adopt a migration tool; remove the committed SQLite file (F-09, F-34).
10. Fix data-model smells: numeric money, real timestamps, settings singleton, FKs/cascades, audit log (F-12, F-13, F-15, F-38).
11. Decide what "autonomous" means: implement or relabel simulated features (F-14); remove random score mutation.
12. Session hardening (F-11, F-24), accessibility pass (F-28), bundle splitting (F-37), docs correction (F-36), disable public API docs (F-17), axios upgrade (F-18).

---

# Questions and Required Verification

**Environment (cannot be answered from the repository):**
1. Vercel production env: are `JWT_SECRET`, `INITIAL_ADMIN_EMAIL`, `INITIAL_ADMIN_PASSWORD`, `OWNER_PASSWORD`, `FERNET_KEY`, `CORS_ORIGINS`, `DATABASE_URL` set, and are the values strong and unique? (F-06, F-09)
2. Neon: does `admin@coretext.local` exist? How many rows are in `user_settings` (the reseed path can add duplicates)? Which users and roles exist? Is 2FA enabled on the owner? (F-06, F-09)
3. Does Vercel scope `DATABASE_URL` away from Preview deployments? (F-25)
4. What client address does `request.client.host` report on the deployed function; is a trusted forwarded header available? (F-19)
5. What Python version does Vercel use for the backend service, and what is the function `maxDuration` on the current plan? (F-08, F-22)
6. Which region is the Neon database in relative to the function region `iad1`? (I-06)
7. Is the GitHub repository public? Has git history ever contained keys or `.env` content? (A dedicated scanner such as gitleaks/trufflehog was not run.) (I-02)
8. Is there a Neon backup / point-in-time recovery policy in place?

**Behavior I recommend confirming locally in a disposable instance before relying on my reading:**
9. Present a pending 2FA token to a protected route and observe the response. (F-01)
10. Log in as a viewer and attempt site deletion, settings read, settings write, and chat. (F-02, F-03)
11. Submit hostile HTML as a chat message with no provider key configured, and set `llm_model` to a hostile string and force a provider failure; observe rendering. (F-04)
12. Fire two simultaneous registrations with one invite code. (F-10)
13. Run `backend/test_smoke_api.py` in a rebuilt venv (Python 3.12 or 3.13 recommended given the 3.15 build failure) and confirm the claimed 33/33 pass. (Testing)
14. Inspect the rendered AI replies for missing Tailwind styles. (F-27)

**Missing information:** contents of the nine unread tab components, `Landing.tsx` markup, and seed data in `init_db.py` lines 260–480 (reviewed only by pattern search); full README/UserGuide prose beyond claim scanning; the actual production database contents; any Vercel Edge or dashboard-level configuration (headers, firewall, deployment protection) that might mitigate F-16/F-17.
