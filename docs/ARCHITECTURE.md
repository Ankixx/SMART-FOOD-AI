# SmartFood AI — System Architecture & Database Design

## 1. Platform Overview
SmartFood AI is a greenfield, multi-platform food label intelligence and personalized purchase recommendation platform. All domain logic, data fusion, ML inference, OCR orchestration, and security enforcement live centrally in the FastAPI backend, backed by PostgreSQL.

```mermaid
flowchart TB
    subgraph Clients
        MOB["Customer Android App (Flutter / Dart)"]
        ADM["Admin Web Panel (React + Tailwind CSS)"]
        WEB["Public Website (React + Tailwind CSS)"]
    end

    subgraph Backend["Centralized Backend (Python + FastAPI + OpenAPI)"]
        AUTH["JWT Auth, RBAC & Session Manager"]
        SCAN["OCR & Image Pipeline (OpenCV + PaddleOCR/Tesseract)"]
        FUSE["Product Intelligence & Data Fusion (Open Food Facts + Optional Gemini)"]
        ML["Scikit-learn ML Engine (NOVA LogReg + Nutrition RF)"]
        REC["Personalized Recommendation Engine (4 Verdicts)"]
        PDF["ReportLab PDF Generator"]
        ADMIN["Protected Admin Management & Audit APIs"]
    end

    DB[("PostgreSQL Database")]
    EXT_OFF["Open Food Facts API"]
    EXT_GEM["Gemini Vision API (Optional, Consented)"]

    MOB --> AUTH
    MOB --> SCAN
    MOB --> FUSE
    MOB --> REC
    MOB --> PDF
    ADM --> AUTH
    ADM --> ADMIN
    WEB --> Backend
    Backend --> DB
    FUSE --> EXT_OFF
    FUSE -.-> EXT_GEM
```

## 2. Repository Structure
```text
SMART-FOOD-AI/
├── backend/                  # FastAPI API, SQLAlchemy models, Alembic, ML/OCR, tests
│   ├── app/
│   │   ├── api/v1/           # Versioned routers (health, auth, profiles, scans, admin, public)
│   │   ├── core/             # Config, security (JWT/Argon2), logging, rate limiting
│   │   ├── db/               # SQLAlchemy base, session, PostgreSQL models
│   │   ├── ml/               # NOVA & Nutrition Grade training/inference modules
│   │   ├── ocr/              # OpenCV preprocessing + PaddleOCR/Tesseract evaluation
│   │   ├── recommendations/  # 4-verdict engine + prototype screening rules
│   │   ├── schemas/          # Pydantic v2 request/response schemas
│   │   └── services/         # Open Food Facts, PDF (ReportLab), optional Gemini Vision
│   ├── alembic/              # Database migrations
│   └── tests/                # Pytest automated test suite
├── apps/
│   ├── admin-web/            # Separate React + Vite + Tailwind CSS administrator panel
│   └── public-web/           # Responsive React + Vite + Tailwind CSS public site + APK portal
├── mobile/                   # Flutter & Dart Android customer application
├── docs/                     # Architecture, ER diagrams, runbooks
├── scripts/                  # DB backup/restore, dev helpers
├── backups/                  # Timestamped backups (git-ignored)
├── .env.example              # Environment variable template (no real secrets)
├── DEVELOPMENT_AUDIT.md      # Local environment & readiness audit
└── PROGRESS.md               # Persistent phase & feature tracker
```

## 3. PostgreSQL Schema Design
Primary database: PostgreSQL (managed via SQLAlchemy 2.0 + Alembic).

```mermaid
erDiagram
    USERS ||--o{ USER_SESSIONS : has
    USERS ||--o| HEALTH_PROFILES : owns
    USERS ||--o{ FAMILY_PROFILES : manages
    USERS ||--o{ PRIVACY_CONSENTS : grants
    USERS ||--o{ SCANS : performs
    USERS ||--o{ SAVED_PRODUCTS : saves
    USERS ||--o{ GROCERY_LISTS : owns
    USERS ||--o{ COMPLAINTS : files
    USERS ||--o{ AUDIT_LOGS : triggers

    PRODUCTS ||--o{ PRODUCT_NUTRITION_FACTS : contains
    PRODUCTS ||--o{ SCANS : referenced_in
    SCANS ||--|| RECOMMENDATIONS : produces
    RECOMMENDATION_RULE_VERSIONS ||--o{ RECOMMENDATIONS : governs

    GROCERY_LISTS ||--o{ GROCERY_LIST_ITEMS : contains
```

### Key Tables & Integrity Guarantees
- **Auth & Sessions**: `users` (UUID PK, unique email & phone, Argon2 password hash, lockout fields, optional 2FA), `user_sessions` (hashed refresh token, revocation timestamp), `email_verification_tokens`.
- **Optional Health & Family Profiles**: `health_profiles` (explicit `privacy_consents` gate; `blood_group` stored only as optional profile metadata and excluded from nutritional rules), `family_profiles`.
- **Product & Nutrition Provenance**: `products`, `product_nutrition_facts` (nullable `value` so missing is never zero; `status` enum: `unavailable`, `verified`, `provisional_ocr`, `calculated`; `source`, `confidence`).
- **Knowledge Base**: `ingredients`, `additives` (INS/E-codes + functional purpose), `allergen_references`, `nutrition_corrections` (user-submitted, admin-reviewed).
- **Scans & Verdicts**: `scans` (provenance map + conflict list + OCR engine/confidence + ML class/grade), `recommendations` (one of 4 verdicts + structured explanations + missing info + rule version FK).
- **Operations & Governance**: `complaints` (ticket ID, evidence files, status workflow), `recommendation_rule_versions`, `ml_model_versions`, `feature_flags`, `announcements`, `apk_releases` (SHA-256 checksum, min SDK, verified flag), `website_contents`, `audit_logs`, `api_usage_logs`, `error_logs`.

## 4. Security & Privacy Architecture
1. **Password Security**: Argon2id hashing via `pwdlib`/`argon2-cffi`; never stored or returned in plaintext.
2. **JWT + Session Management**: Short-lived access JWT + rotating, revocable refresh tokens stored hashed in `user_sessions`.
3. **Strict RBAC & Separation**: Separate admin login route; no public admin registration; brute-force lockout; immutable `audit_logs`; admins cannot access plaintext passwords, secrets, or unrestricted private health profiles.
4. **Input & Upload Validation**: Pydantic v2 validation, parameterized SQLAlchemy queries, MIME/magic-byte & size checks on label/evidence uploads.
5. **External API & AI Safety**: Open Food Facts calls use strict timeouts and caching; optional Gemini Vision runs only when `GEMINI_API_KEY` is configured in backend `.env` and the user explicitly consents.

## 5. Administrator Foundation (Phase 6A)
- Admin access uses a separate `/api/v1/admin/auth/*` login flow and a dedicated nullable `users.admin_role`; the customer `users.role` and customer login tokens remain separate. Admin bearers cannot call customer-only profile endpoints.
- Refresh tokens are rotated and stored hashed in `user_sessions`; the browser receives refresh and CSRF cookies while the access token stays in frontend memory. Renew and logout validate the CSRF cookie/header pair and configured Origin. Admin API responses use `Cache-Control: no-store`.
- `super_admin` can manage administrators, dashboards, and audit activity. `product_manager` can read the aggregate dashboard and existing recommendation rules endpoint but cannot read audit events. `complaint_reviewer` and `analyst` receive only their defined aggregate dashboard and own-session access in Phase 6A; their future workflow permissions have no endpoints yet. Administrator changes, login outcomes, session revocation, and other admin actions are audited.
- Audit log changes and deletions are rejected by SQLAlchemy listeners and a PostgreSQL trigger installed by migration `d49fb90d80e1`. This is an application/database integrity control, not tamper-proof storage against database owners.
- Dashboard counts come from persisted domain records. API lookup totals count only rows present in `api_usage_logs`; they do not estimate unrecorded requests. ML cards read the local model registry and check artifact availability. These are operational summaries, not safety certifications.
- The Phase 6A React panel includes sign-in, dashboard, session controls, audit log review, administrator management, responsive navigation, and pending markers for later Phase 6 modules. Complaint review, catalog, release, and CMS workflows remain future work.
## Phase 6E publishing boundary

`app/api/v1/publishing.py` owns protected `/admin/publishing/*` commands and read-only `/public/*` projections. The public API constructs an explicit allowlist of fields; it never serializes ORM storage paths, principals, credentials or customer records. No complete public website was added in this phase.

`apk_releases` is extended with lifecycle, package/certificate identity, debug status, optimistic revision and recommendation fields. Metadata absent before upload is nullable. Binary uploads stream to generated private filenames; `services/apk_validation.py` checks bounded ZIP structure and CRCs before running configured AAPT2 and apksigner tools without a shell. Signature validity, expected metadata, approved package, approved certificate and non-debug identity are separate gates. Public distribution also requires an owner-enabled server setting. Publication and downloads recheck file integrity; publication reruns SDK inspection. Archived releases are removed from the recommended channel. A partial unique index enforces one recommendation; PostgreSQL advisory/row locks serialize lifecycle mutations.

`website_contents` retains the editing draft and a pointer to its published version. `website_content_revisions` stores immutable title/body snapshots. Draft edits and rollback create new revisions while preserving any existing public snapshot until an explicit publication or unpublication. Legal publication requires a recorded review reference. Plain-text sanitization and React text rendering prevent stored HTML execution; Phase 7 consumers must render these `format=plain_text` fields as text, never raw HTML. Localized entries are explicit and do not silently replace original language text.

Migration `a6e91c4d8b20` extends the existing tables without deleting records. Audit writes share each mutation transaction. PostgreSQL triggers and ORM listeners reject revision/audit modification or deletion. Existing administrator auth, CSRF, CORS, security headers and customer isolation remain in use. All new management permissions are restricted to Super Admin.

`services/publishing_analytics.py` supplies real aggregates for the administrator charts and `scripts/export_publishing_results.py`. Public-snapshot pointers determine content publication counts; absent download telemetry is null/unavailable. The eight PNG/SVG pairs and aggregate JSON snapshot are under `docs/results/publishing/`. [Checkpoint evidence](PHASE6E_CHECKPOINT.md) documents tests, backups, APK inspection and remaining manual verification.
