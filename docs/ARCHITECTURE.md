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
