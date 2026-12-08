# AGENTS.md — SmartFood AI Continuation & Coding Guide

This file provides repository instructions for Codex and other AI coding agents working on **SmartFood AI** (`Know What You Eat. Choose What You Buy.`).

## Project Identity & Stack (Greenfield Build)
- **Customer Android App** (`mobile/`): Flutter 3.50.2 / Dart 3.14.2 (runtime-configurable `API_BASE_URL` via `--dart-define`; never hardcode `localhost` in release APK).
- **Admin Web Panel** (`apps/admin-web/`): React 19 + Vite 6 + Tailwind CSS v4 (separate secured admin auth, RBAC, audit logs).
- **Public Website** (`apps/public-web/`): React 19 + Vite 6 + Tailwind CSS v4 (real APK download link only after verified APK build).
- **Centralized Backend API** (`backend/`): Python 3.12 + FastAPI + OpenAPI (`/api/v1/docs`).
- **Primary Database**: PostgreSQL 19 (SQLAlchemy 2.0 ORM + Alembic migrations in `backend/alembic/`). SQLite is strictly for isolated local unit tests (`backend/tests/conftest.py`).
- **AI/ML & OCR Engine** (`backend/app/ocr/`, `backend/app/ml/`):
  - OpenCV preprocessing (`preprocessor.py`)
  - Hybrid OCR (`engine.py`): RapidOCR (PaddleOCR PP-OCRv4 ONNX) + Tesseract 5.5.3 (`TESSERACT_CMD` env setting)
  - Trained scikit-learn models (`backend/ml_artifacts/`):
    - `nova_tfidf_logreg` `v1.0.0` (TF-IDF + Logistic Regression, NOVA 1–4)
    - `nutrition_rf` `v1.0.0` (MedianImputer with missingness indicators + Random Forest, Grades A–E)
  - Knowledge Base (`backend/app/data/knowledge_base.json`, `knowledge_base.py`): Codex INS/E additives, 14 priority allergens, vegan/vegetarian screening.

## Non-Negotiable Rules (Read `.agents/rules/` for full details)
1. **Data Integrity (`01-data-integrity.md`)**:
   - Never invent or zero-fill missing nutrients, product prices, or availability. Keep missing values as SQL `NULL` / JSON `null` with `status="unavailable"`.
   - Distinguish `unavailable`, `verified`, `provisional_ocr`, and `calculated`.
   - **Bill Generation**: Calculate subtotal/total only from manually entered or verified prices; label outputs clearly as a downloadable **purchase estimate**, never an official retailer invoice.
   - **Complaint Reporting**: Support structured complaints with product/barcode/images/evidence, PDF export, internal submission, and admin review; never claim complaints were submitted to government authorities without an actual authorized submission.
   - **Multilingual (`en`, `kn`, `hi`, extensible)**: Preserve original label/OCR/ingredient text and clearly distinguish translated summaries/UI text.
   - Never merge different products, variants, or formulations during data fusion. Track field-level provenance and flag nutrient conflicts transparently.
   - Never label additives harmful merely for being present; explain their functional purpose neutrally.
   - Never present ML predictions as official medical or food-safety certifications. Blood group must never drive dietary/nutritional advice.
   - Do not retrain existing ML models without a demonstrated technical need.
2. **Purchase Recommendations (`02-recommendation-engine.md`)**:
   - Four verdicts: `BUY — CONDITIONAL CHOICE`, `BUY WITH CAUTION`, `AVOID BUYING`, `VERIFY BEFORE BUYING`.
   - Refrain from ranking products on incompatible nutrition bases or incomplete data.
3. **Security & Privacy (`03-security-privacy.md`)**:
   - Argon2id password hashing, JWT access + revocable refresh tokens, Pydantic input validation, upload MIME/magic-byte & size checks, strict RBAC & IDOR checks.
   - Explicit user consent required before collecting sensitive health profile fields and before sending any image to Gemini Vision (`ENABLE_GEMINI_VISION` + `GEMINI_API_KEY` in backend `.env` only).
   - Never hardcode passwords, API keys, or admin credentials. Never ship secrets in frontend or APK.
4. **Engineering & Testing (`04-engineering-and-testing.md`)**:
   - Back up before major edits (`scripts/backup_project.ps1` -> `backups/`).
   - Report only tests and commands actually executed. Never fabricate model accuracy or test passes.
   - Update `PROGRESS.md` and `DEVELOPMENT_AUDIT.md` after every completed phase/task so work can resume cleanly across sessions.

## Key Workflows & Commands (Windows PowerShell)
- **Phase prompts**: `.agents/workflows/phase-1-audit.md` through `phase-10-final-delivery.md`
- **Backend tests**:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m pytest -v
  ```
- **Start Backend API**:
  ```powershell
  cd backend
  .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
  ```
- **Frontend builds** (`apps/admin-web` or `apps/public-web`): `npm.cmd run build`
