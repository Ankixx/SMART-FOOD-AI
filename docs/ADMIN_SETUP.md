# SmartFood AI Administrator Panel Setup

This guide covers the Phase 6A administrator foundation, Phase 6B catalog/knowledge-base/customer/nutrition-correction workflows, and Phase 6C recommendation rule governance (`/rules`), trusted ML model governance (`/models`), and evaluation results (`/results`). Complaint review, CMS, release, and later governance workflows remain separate phases (Phase 6D+).

Trusted model artifact hashes are controlled by deployment configuration in `backend/app/data/trusted_models.json` and cannot be modified via administrator APIs.

## 1. Configure PostgreSQL and run migrations

From the repository root, run the interactive local helper if PostgreSQL 19 is installed:

```powershell
.\scripts\setup_postgres_local.ps1
```

The helper validates database identifiers, prompts for passwords without putting them in SQL or process arguments, URL-encodes the application password, and refuses to take over a database owned by another role. It creates or configures the local `backend/.env`; that file must remain untracked. The helper does not run migrations.

Then apply migrations:

```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
```

Do not use the development placeholder credentials in `.env.example`. The PostgreSQL migration must be applied before starting the panel against a live database.

## 2. Create the first administrator

Run the provisioning command from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m app.cli.create_admin
```

The first provisioned administrator is a `super_admin`. The command prompts for identity details and a password in the terminal; passwords must be at least 14 characters and are stored as Argon2id hashes. It refuses to overwrite an existing account or promote an existing customer. Do not pass passwords on the command line or in chat.

After a super administrator exists, additional administrators can be provisioned with one of these roles:

```powershell
.\.venv\Scripts\python.exe -m app.cli.create_admin --role product_manager
.\.venv\Scripts\python.exe -m app.cli.create_admin --role complaint_reviewer
.\.venv\Scripts\python.exe -m app.cli.create_admin --role analyst
```

## 3. Start the services

Start the API in one terminal:

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --reload-include ".env" --port 8000
```

Start the administrator panel in another terminal:

```powershell
cd apps/admin-web
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5174`. The API documentation is at `http://127.0.0.1:8000/api/v1/docs`. The panel reads `VITE_API_BASE_URL` if set; otherwise it uses `http://localhost:8000/api/v1`.

Configuration comes from `backend/.env` and process environment variables. If database setup succeeds but login returns HTTP 500, run `Invoke-RestMethod http://localhost:8000/api/v1/health/ready` in PowerShell. Expect `ready` and `connected`. On Windows, an older Uvicorn reloader can share the port. Stop the stale project server in its terminal before starting a replacement. Use the same hostname for the panel and API so the panel can read the CSRF cookie.

For deployment, use HTTPS, set `APP_ENV=production` so refresh cookies receive the Secure attribute, set explicit trusted `CORS_ORIGINS`, and keep secrets only in the backend environment. The local in-memory login rate limiter is per process; the persisted account lockout is shared through user records.

## 4. Phase 6A roles and permissions

| Role | Phase 6A access |
|---|---|
| `super_admin` | Aggregate dashboard and audit activity, operational health, audit log, own session controls, administrator role and active-state management |
| `product_manager` | Aggregate dashboard, operational health, existing recommendation rules read access; no audit or administrator management |
| `complaint_reviewer` | Aggregate dashboard and own session controls; catalog modification is denied |
| `analyst` | Aggregate dashboard, operational health and model status, own session controls; write operations are denied |

Existing legacy admin accounts without an `admin_role` continue to be checked by the existing admin dependency for compatibility. The new panel’s protected administrator operations are role-scoped. Provisioned admin tokens are rejected by customer-only profile APIs.

## 5. Phase 6A API surface

- `POST /api/v1/admin/auth/login`, `/renew`, `/logout`
- `GET /api/v1/admin/auth/me`, `/permissions`, `/sessions`
- `DELETE /api/v1/admin/auth/sessions/{session_id}`
- `GET /api/v1/admin/dashboard/metrics`, `/activity`, `/health`
- `GET /api/v1/admin/audit-logs`
- `GET /api/v1/admin/administrators`, `PATCH /api/v1/admin/administrators/{user_id}`

Refresh tokens are kept in an HttpOnly cookie, access tokens stay in frontend memory, and refresh/logout use a CSRF cookie/header pair. Login, role changes, deactivation, and session events are audited. Audit rows cannot be updated or deleted through the ORM; PostgreSQL also enforces this with a trigger. Optional 2FA is not implemented in this milestone.

## 6. Dashboard interpretation

- User, saved report, complaint, scan, and recommendation counts are persisted database records. “Active in 30 days” means a user with a persisted scan in that interval.
- Verdict and complaint charts summarize persisted records only. They are not substitutes for a clinical or food-safety decision.
- “Recorded barcode lookups” counts `api_usage_logs` rows matching barcode lookup paths. Requests that were not logged are not inferred or included.
- Model versions and evaluation values are read from `backend/ml_artifacts/registry.json`; model status also checks whether required artifacts are available. The scores describe stored model evaluations, not current certification.
- Missing dependencies are reported unavailable/degraded rather than represented as successful checks. Dashboard responses do not include customer health profile data or audit metadata.

## 7. Phase 6B API and UI surface

- `GET/PATCH /api/v1/admin/customers` and customer status/session endpoints; masked phone values and no health/family profile fields are returned.
- `GET/POST/PUT /api/v1/admin/products`, plus safe product archival.
- `GET/POST/PUT /api/v1/admin/ingredients`, `/additives`, `/allergens`, plus safe archival.
- `GET /api/v1/admin/nutrition-corrections` and approve/reject review endpoints.
- The React panel includes Customers, Products, Ingredients, Additives, Allergens and Nutrition corrections routes. Navigation alone is never authorization: every endpoint separately enforces the server-side role permission.
- Approved ingredient, additive and allergen changes synchronize the active analysis engine's JSON override file. The validated repository baseline remains the fallback.
- Live migration: `f3b7c2a91d40`. The migration is additive and must not replace existing PostgreSQL catalog records.

## 8. Verification commands

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -m "not live_off" -v
.\.venv\Scripts\alembic.exe upgrade head --sql
cd ..\apps\admin-web
npm.cmd run lint
npm.cmd run test
npm.cmd run build
```

The SQL generation command validates migration DDL without applying it to a database. Run `alembic upgrade head` only after configuring the intended local PostgreSQL database.

## Internal support desk

Sign in at `http://localhost:5174` with an existing administrator account. Super administrators can open Complaints, Reports, Notifications and Complaint analytics. Complaint reviewers can open unassigned cases and their own cases, claim a case and access analysis reports linked by both customer and scan. Analysts can open aggregate complaint analytics. Product managers have no support desk permissions.

1. For a Phase 6C browser check, sign in as Super Admin and open **Recommendation rules**, **ML models** and **Evaluation results**. Check the effective rule version and custom version list, inspect the two registry entries and open a measured evaluation chart.
2. Open **Complaints**, search by ticket, product or barcode and select a case. Review its masked customer reference, product, evidence images and any linked analysis reports. A submitted complaint is retained for internal review. Only drafts can be deleted by their owner.
3. Select an eligible reviewer, then move the case from Submitted to Under review. Enter an internal note or customer-facing response in its respective field and confirm **Save review**. Additional information required can return to Under review. Resolved and Rejected are terminal and require a response. If another reviewer saved first, reload the case before editing.
4. Use **Prepare PDF**, then **Download PDF** on the case or report. Analysis-report previews and exports include product facts. Customer health profiles and personalized advice are excluded. Complaint PDFs include the customer-visible case fields.
5. Open **Notifications** to inspect delivery history by category, timestamp and read state. The customer sees their own event and marks it read in the existing application. Delivery is in-app. Repeat a saved status change to check that a second event cannot be generated from a stale view.
6. Open **Complaint analytics** and select a date range. Use an authorized test environment with test records for a populated walkthrough. The live database may display empty states. Analysts can cross-check aggregate counts and should receive an access-denied page at `/complaints` and `/reports`.

The support module reuses existing tables at migration `f3b7c2a91d40`. To regenerate the seven aggregate chart pairs, run `backend\.venv\Scripts\python.exe scripts/export_support_results.py` from the repository root. This opens a read-only PostgreSQL snapshot.
## Phase 6E release and content management

See [checkpoint details and exact API inventory](PHASE6E_CHECKPOINT.md). Local PostgreSQL migration head is `a6e91c4d8b20`; a verified backup preceded migration. The migration preserves records and introduces immutable CMS revisions. Reverting requires restoring a verified backup, not a destructive downgrade.

Only **Super Admin** has `releases:read/write/publish`, `content:read/write/publish`, and `publishing:analytics`. All mutations require the existing administrator bearer, CSRF header/cookie and an expected revision for edits/actions. Uploads send raw APK bytes with `application/vnd.android.package-archive`, not multipart form data. Browser upload progress reaches 100% before SDK inspection finishes.

In Windows PowerShell, configure the trusted SDK directory for the backend process without overwriting `.env`:

```powershell
cd C:\Users\ASUS\OneDrive\Desktop\SMART-FOOD-AI\backend
$env:ANDROID_BUILD_TOOLS_DIR = 'C:\Users\ASUS\AppData\Local\Android\Sdk\build-tools\36.0.0'
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Use this command when port 8000 is available; restart an existing owned backend through the normal project launcher instead of running a second listener. Java must be on PATH. The default maximum upload is 250 MiB. SDK metadata/signature checks never execute an uploaded application. Missing configuration/tools return an unavailable response and block publication.

`APK_APPROVED_PACKAGE` and `APK_APPROVED_CERT_SHA256` are deployment-controlled production identities. Leave `ENABLE_PUBLIC_APK_DOWNLOADS=false` until the owner approves public distribution; do not configure a debug certificate as a production identity. A valid signature alone cannot validate a debug build for publication. Phase 8 owns the final signed release. There are no seeded legal pages or published APKs at this checkpoint.

Manual browser walkthrough (pending; use authorized accounts and a test environment for content publication):

1. Sign in at the administrator panel and open **APK releases**. Check empty states, search, status filters and responsive navigation. Create a draft with matching APK version/package metadata. Open its details/history.
2. Upload a malformed file and confirm a clear rejection with no downloadable file. With the trusted SDK configured, upload the existing debug APK using package `com.smartfood.ai.smartfood_ai`, version `0.1.0`, code `1`. Check progress, size, SHA-256, certificate identity, API 24 and the debug-build indicator. Validate must remain blocked. Do not publish the debug APK or enable public distribution.
3. Open **Website content**, create a plain-text draft, preview, save another revision and inspect history/audit dates. Draft-only slugs must return 404 from `/api/v1/public/content/{slug}`. Repeat with a Kannada/Hindi entry to check that the saved language is preserved.
4. In an authorized isolated test environment, publish a non-legal FAQ with the confirmation dialog, verify `/api/v1/public/faqs`, edit its draft, and confirm the public snapshot stays unchanged. Restore an older version as a new draft, then explicitly publish or unpublish it. Stale revisions must return a conflict requiring reload.
5. Open **Privacy policy** and **Terms and conditions**. Keep real documents in draft until reviewed. The publication dialog requires confirmation of approval and a reference; the API independently requires that reference for every legal publication. No review is implied by entering draft text.
6. Open **Release analytics**. Cross-check actual stored counts; content with a published snapshot still counts as published while a later draft is edited. Download activity must remain unavailable. Confirm other administrator roles receive access denial, including on direct URLs and API uploads.
7. Check narrow/mobile layout, keyboard navigation, loading/error messages, refresh/session renewal and logout. Record observed browser results separately from automated API/React test results.

Regenerate actual charts from the repository root with `backend\.venv\Scripts\python.exe scripts/export_publishing_results.py`. This uses a read-only PostgreSQL snapshot and preserves earlier chart folders. Release and content detail pages show the newest 200 history entries/revisions; older revisions remain stored. Download counters are intentionally unavailable because completed transfers are not reliably measured.
