# CoreText Executive OS — Status (current state)

_Last updated: 2026-12-10 (monetization ledger, legal pages, og:image; builds on a4f5896 hardening)._

This is the **single current-state view**. `CoreText-Analysis.md` is the canonical finding list (F-IDs match that file: e.g. F-09 cold-start env apply, F-11 2FA step-up, F-19 rate-limit, F-28 modal a11y, F-30 CORS, F-35 owner-email default). Earlier contradictory ledger rows in this file's git history (remapped F-IDs, mixed "deferred/done", mixed test counts) are superseded by this table. `HANDOVER.md` remains the chronological ledger.

## Current state (canonical)

| Area | State | Notes / limit |
|---|---|---|
| Live deploy | **Production healthy** (last probed 2026-12-09) | `https://coretext.vercel.app` serves the landing page + SPA; `/api/health` 200; `/api/docs|openapi.json|redoc` 404; unauth `/api/sites` 401; bad login 401 generic; CORS restricted to configured origins. Auto-deploys from `main` (Vercel). |
| Landing / request access | **Live** | Landing redesign + SEO/meta/favicon/robots deployed (`2cf8555`, `4847ea0`). "Request access" mailto is gated on `VITE_CONTACT_EMAIL` (build-time). `VITE_CONTACT_EMAIL` is now set in Production env; it takes effect on the **next production build/deploy**. |
| Monetization pipeline | **Real bookkeeping (not an integration)** | Admin can add opportunities and log a captured monthly gain; capture is claimed atomically (no double apply), adds the gain to `monthly_revenue` and `gain × ASSET_VALUE_MULTIPLE` (env, default 36, clamp 0..120) to `asset_value`, writes a row to `monetization_captures` (alembic `0002`; also created by boot `create_all`), and is audited. Amounts are entered by the user; nothing is detected from analytics. Seeded recommendations are demo fixtures; radar/attribution rows are display-only seed data. **Reversal exists** (`POST /monetization/captures/{id}/reverse`, admin): subtracts the stored gain and asset delta exactly once (409 on repeat), keeps the row marked reversed, excludes it from the total, audited. Boot self-heal adds `reversed_at/reversed_by` to the existing prod table; alembic `0003`. |
| Marketing site / legal | **Deployed with this batch** | Modules 01–05 and 07 (Decay scanner) labelled Live, 06 and 08–09 labelled Tracker (user-entered bookkeeping, no external publishing). `/privacy` and `/terms` (SPA routes, drafts: no named legal entity, no governing-law clause, **need counsel review**; 2026-12-11 pass corrected them against the code: audit-log contents, rate-limit keys, deletion path, hosting logs, cross-border processing, and removed a promise the app did not keep), `og:image` (`/og.png`, 1200×630) + Twitter card meta. Contact is `mailto:` only (`VITE_CONTACT_EMAIL`); no form, no `security.txt`. Google Fonts is a third-party request (disclosed in Privacy). |
| Auth (login / 2FA) | **Fixed and deployed (a4f5896)** | Root cause of "can't log in now (even with 2FA)" was frontend: the login form always submitted the password step (`handleSignIn`) even when a 2FA temp token was present, so the TOTP step re-ran password login and reset. Fix: form routes to the 2FA verify handler when `totpTempToken` is set (`frontend/src/components/Login.tsx`). Backend 2FA/temp-token/throttle path already covered by smoke. **Live browser verification still required after deploy.** |
| Owner password bootstrap | **Fixed (bootstrap-only)** | `OWNER_PASSWORD` is applied only when the owner account is first created, or during an explicit one-time reset (`OWNER_PASSWORD_BOOTSTRAP_RESET=1` + `OWNER_PASSWORD`, which also bumps `token_version`; remove both after deploy). It is **ignored on normal boots**, so a password changed in Settings survives cold starts. Existing prod DB password is unchanged by this code path. |
| 2FA (owner) | **Operator action required** | Owner 2FA was off at last probe (`totp_required=false`). Enabling it requires the owner to sign in → Settings → Enable 2FA and save backup codes (cannot be done by the agent). Do this now; the owner holds the only configured LLM key. |
| RBAC / session | **Done** | Typed session JWT (`typ=session`, `tv`/`token_version` revocation), role gates (`admin` for mutations, `owner` for user/invite/settings admin ops), protected pinned owner, write-only/masked settings responses. |
| Tenancy (real second users) | **Done (minimal, honest)** | `sites.owner_id` (FK) added + backfilled to pinned owner on boot. Visibility: `owner` = all sites; `admin` = own sites + legacy/unowned (NULL) sites; `viewer` = own sites only. New sites are owned by the creating user. Cross-tenant reads/mutations return 404 (no existence leak). **Implication:** inviting a real second admin/viewer gives them an empty workspace until they create sites (or an admin creates them) — there is no shared workspace and no ownership-transfer UI. Hive rows are name-keyed (no site_id) and are filtered to sites visible to the user. |
| LLM keys at rest | **Encrypted when `FERNET_KEY` is set** | Settings API keys are encrypted at rest (Fernet, `enc::` prefix) on write and legacy plaintext is migrated on boot; routes decrypt only in-memory for the provider call. **Limit:** if `FERNET_KEY` is missing (local dev), values remain plaintext — prod has `FERNET_KEY`. Not a KMS/HSM. |
| Rate limiting | **DB fixed-window, atomic** | Login (per-IP + per-account failure counter, reset on success), register, 2FA verify, chat, and atomize (`/portfolios/atomize`) use a DB fixed-window limiter with a single conditional UPDATE (blocked retries do not extend the window). **Limit:** still DB-backed (not Redis/distributed-token-bucket); adequate for current scale, not a hardened global edge limiter. |
| Modals a11y (F-28) | **Done** | Settings, User Management, Invitations, Add Suite, Atomize: Escape closes, Tab is trapped, focus restored on close (`useModalA11y`). |
| Migrations | **Alembic baseline added; boot migrations retained** | `backend/alembic` + baseline `0001` (`alembic upgrade head` works on a fresh DB). Legacy `_migrate_*` boot helpers remain so existing prod/SQLite self-heal without a manual migration step (Vercel does not run `alembic upgrade` on boot). |
| Decay Shield (module 06) | **Live (scanner)** | Real scanner: fetches up to 30 public pages (sitemap.xml, else homepage links; robots.txt honoured), 22 s budget, SSRF-guarded fetcher (`safe_fetch.py`, tested). Heuristic staleness score (modified date, year in headline, dead/redirected page, broken outbound links), not a ranking prediction. Re-check verifies a single page; "Mark handled" records a decision only and changes nothing on the site. AI refresh briefs need a provider key in Settings. Demo rows stay visible, badged "Sample". Limits: JS-rendered or bot-blocking sites scan poorly; 30 pages per scan; scans rate-limited (3/site/hr). Scanning sets the site's `predictive_health_score` (100 minus mean page score). Alembic `0004` + boot self-heal. |
| Tests / build (this workspace) | **Passing locally** | Backend smoke: `126 passed, 0 failed` (plus `test_safe_fetch.py`: 36 passed) (`cd backend && JWT_SECRET=... /tmp/coretext-fix-venv/bin/python test_smoke_api.py`). Frontend: `npm run build` passes (tsc + vite; pre-existing >500kB chunk warning). Alembic upgrade/downgrade/upgrade cycle verified on a throwaway SQLite DB. |
| CI / preview / deploy safety | **Partial / operator decisions** | GitHub Actions workflow exists (`.github/workflows/ci.yml`: backend smoke + frontend build/audit) but remote run status was not re-confirmed from this environment (no `gh`). Vercel preview has no `DATABASE_URL` (by design, to avoid prod writes) so previews are not fully functional. Auto-deploy-on-push-to-main remains. A Neon preview branch + CI-gated promotion would reduce risk but requires Vercel/Neon operator setup (not silently changed here). |
| Secrets / rotation | **Operator action required** | Any secrets previously pasted in chat/transcripts (Neon/Resend/Upstash/owner password) must be treated as compromised and rotated out-of-band; never commit them. This file records no secret values. |

## Not done / honest limits
- No end-to-end browser run in this environment (no Chrome). Login/2FA fix is verified by code path + backend smoke; confirm in a real browser after deploy.
- No ownership-transfer/shared-workspace UI; tenancy is isolation-first.
- DB limiter is atomic per-row but not a globally-distributed Redis limiter.
- Secret rotation and owner 2FA enrollment are human/operator actions.
- Deleting a user is refused (409) while they still own sites; there is no reassign/transfer UI. Audit rows keep the account email after deletion by design (disclosed in the Privacy page).
- Preview deployments need a non-prod `DATABASE_URL` (Neon branch) to be useful; currently intentionally unset. 

## How to verify locally
```bash
# backend smoke (trusted venv)
cd backend && JWT_SECRET=smoke-test-secret-32bytes-minimum!! /tmp/coretext-fix-venv/bin/python test_smoke_api.py

# frontend build
cd frontend && npm run build

# alembic (fresh throwaway DB)
cd backend && DATABASE_URL=sqlite:////tmp/ct-alembic.db JWT_SECRET=smoke-test-secret-32bytes-minimum!! /tmp/coretext-fix-venv/bin/alembic upgrade head
```
