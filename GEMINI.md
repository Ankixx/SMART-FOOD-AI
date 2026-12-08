# SmartFood AI

Intelligent food label analysis and personalized purchase recommendation platform (greenfield build).
Tagline: Know What You Eat. Choose What You Buy.

## Who I am
CSE (AI/ML) student, basic programming knowledge. Explain decisions briefly in simple language. Implement real code, run tests, fix errors. Do not give generic advice.

## Platform Components (Greenfield Architecture)
1. Customer Android app (`mobile/`): Flutter & Dart (APK)
2. Separate secured admin web panel (`apps/admin-web/`): React + Tailwind CSS
3. Public website (`apps/public-web/`): React + Tailwind CSS with real APK download page
4. Centralized backend API (`backend/`): Python + FastAPI + OpenAPI
5. Persistent database: PostgreSQL (SQLAlchemy + Alembic migrations)
6. AI/ML food analysis engine (`backend/app/ml/`, `backend/app/ocr/`): OpenCV, PaddleOCR/Tesseract evaluation, scikit-learn (NOVA TF-IDF + Logistic Regression, nutrition grade Random Forest), Open Food Facts API, optional Gemini Vision API
7. Personalized purchase recommendation engine (`backend/app/recommendations/`)

## Non-negotiables
- Never invent or zero-fill missing nutrients, product prices, or availability. Distinguish unavailable, verified, provisional OCR, and calculated values.
- Grocery basket bill generation calculates subtotal/total only from manually entered or verified prices and outputs a downloadable **purchase estimate** (never an official retailer invoice).
- Complaint reporting supports PDF export, internal submission, and admin review; never claim government authority submission without an actual authorized submission.
- Multilingual support (`en`, `kn`, `hi`, extensible) preserves original label text and clearly distinguishes translated content.
- No fake data, mock production analysis results, nonfunctional buttons, or fabricated model accuracy.
- Back up before changing important files (`backups/` with timestamp).
- Report only test results actually executed.
- Ask before paid API usage, destructive actions, or public release.
- Secrets only in `.env` (backend). Never hardcode passwords, API keys, or admin credentials, and never ship secrets in frontend or APK.
- If external tools or credentials are unavailable locally, document the blocker clearly and continue independent implementation.

## Where things are
- Detailed rules: `.agents/rules/`
- Phase workflows: `.agents/workflows/` (run with `/phase-N-name`)
- Progress tracker: `PROGRESS.md` (update after every task)
- Environment & architecture audit: `DEVELOPMENT_AUDIT.md`
- Architecture & DB design: `docs/ARCHITECTURE.md`
- Requirements traceability: `docs/REQUIREMENTS_TRACEABILITY.md`
