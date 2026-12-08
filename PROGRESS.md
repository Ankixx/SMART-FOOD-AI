# SmartFood AI — Project Progress Tracker

**Current Phase:** Phase 5 — Milestone 5A Complete → Next: Milestone 5B  
**Last Updated:** 2026-12-08

## Implemented
- **Phase 1**: Greenfield architecture (`docs/ARCHITECTURE.md`), `AGENTS.md`, `docs/REQUIREMENTS_TRACEABILITY.md`, `.env.example`, `.gitignore`, FastAPI skeleton, Argon2id + JWT helpers, SQLAlchemy 2.0 ORM (28 core tables + 2 Phase 5 tables), React + Tailwind v4 shells, backup & PG setup scripts (`scripts/`).
- **Phase 2 — Core AI/ML Food Analysis Engine**: OpenCV preprocessing, Dual Hybrid OCR (`RapidOCR PP-OCRv4` + `Tesseract 5.5.3`), Knowledge Base (`knowledge_base.json`), Nutrition Parser, trained `nova_tfidf_logreg` `v1.0.0` & `nutrition_rf` `v1.0.0`, `/api/v1/analysis/*`.
- **Phase 3 — Product Intelligence & Data Fusion**: GS1 barcode validation, Open Food Facts client & DB caching, validated multi-source fusion with variant/conflict guards, optional consented Gemini Vision, manual entry/corrections/comparison/alternatives, `/api/v1/products/*`.
- **Phase 4 — Personalized Purchase Recommendations**: Versioned rules (`rules_config.py`), 4-verdict engine (`engine.py`), personalized comparison/alternatives (`personalized_tools.py`), grounded local-first AI assistant (`assistant.py`), `/api/v1/recommendations/*`.
- **Phase 5 — Milestone 5A (DB Migration, Auth APIs, Flutter Architecture & Design System)**:
  - Extended ORM models (`backend/app/db/models.py`: `User.preferred_language`, `User.notification_preferences`, `GroceryListItem` INR price fields, `GroceryBillEstimate`, `SavedReport`, extended `Complaint` metadata) and generated Alembic migration `c49493d2668a_phase5_customer_features.py`.
  - Added PostgreSQL local setup helper `scripts/setup_postgres_local.ps1` (no hardcoded credentials).
  - Implemented complete customer auth & session APIs (`backend/app/api/v1/auth.py`, `backend/app/schemas/auth.py`): `/register`, `/login` (with lockout & admin separation), `/refresh` (token rotation), `/logout`, `/sessions`, `/verify-email`, `/forgot-password` (honest SMTP status), `/reset-password`, `/me`, `/account` deletion, plus sliding-window rate limiting.
  - Generated Flutter Android platform runner (`mobile/android/`), configured Android permissions (`INTERNET`, `CAMERA`, debug-only cleartext), and implemented Material Design 3 light/dark theme (`theme.dart`), extensible `en`/`kn`/`hi` l10n (`l10n.dart`), `ApiClient` with JWT refresh retry (`api_client.dart`), `AppState` with `SecureTokenStore`/`MemoryTokenStore` (`app_state.dart`), reusable widgets (`common_widgets.dart`), Splash, Onboarding, Login, Register, Forgot/Reset Password, and 5-tab `MainShell`.

## Tested
- **Offline Backend Suite (`pytest -m "not live_off" -v`)**: **37 passed in 20.15s** (34 existing Phases 1–4 tests + 3 comprehensive Milestone 5A auth test suites in `backend/tests/test_auth.py` covering registration, duplicate email/phone rejection, Argon2id storage, login lockout, admin portal separation, refresh rotation, logout revocation, session listing, email verification, password reset, and account deletion).
- **Live Open Food Facts Integration (Phase 4 run)**: **1 passed in 4.22s**.
- **Alembic Migrations**: `alembic upgrade head --sql` (PostgreSQL DDL) and `alembic upgrade head` (SQLite) exited `0` for `7b6d39f780b9` → `c49493d2668a`.
- **Flutter Analyze & Widget Tests (`mobile/`)**:
  - `flutter analyze`: `0 errors`, `0 warnings`, `9 info` (`deprecated_member_use` notice for `flutter/material.dart` in Flutter 3.50).
  - `flutter test`: **3/3 passed** (`SmartFoodApp` onboarding→login→register flow, `AppL10n` `en`/`kn`/`hi`, `VerdictBadge` 4 verdicts).

## Partially working
- **PostgreSQL 19 live DB migration**: PostgreSQL 19.0 is running on port `5432` and all migrations generate valid PostgreSQL DDL; local `.env` credentials (`scripts/setup_postgres_local.ps1`) have not yet been entered by user.
- **Flutter Customer Mobile App (`mobile/`)**: Milestone 5A architecture, theme, localization, onboarding, and auth screens are implemented and tested; Milestones 5B–5E screens (profiles, scanners, analysis results, assistant, comparison, grocery/bills, PDF reports, complaints, notifications) are next.

## Pending
- **Milestone 5B**: Customer & family profile CRUD APIs + Flutter Home Dashboard, Health/Family Profile screens, Barcode Scanner, Label Camera/Gallery Scanner, Product Search.
- **Milestone 5C**: Flutter Food Analysis, 4-Verdict Recommendation, AI Assistant, Comparison, and Alternatives screens.
- **Milestone 5D**: Grocery Lists, Bill Estimate PDF, Food Analysis PDF Reports, Complaint Builder/PDF/Tracker, History & Favorites.
- **Milestone 5E**: Full Multilingual screen wiring, Notifications & Preferences, Privacy, Settings & Account Management.
- **Milestone 5F**: End-to-end integration tests, `flutter build apk --debug`, emulator/device check.
- **Phases 6–10**: Admin Web Panel, Public Website, Release APK, Security/Integration Suite, Final Delivery.

## Blockers
1. **Local `backend/.env` PostgreSQL credentials not yet configured** (run `scripts/setup_postgres_local.ps1` locally to configure without exposing passwords).
2. **SMTP Email Provider not configured**: Email verification & password reset generate hashed DB tokens cleanly, with honest `smtp_not_configured` status instead of simulated sending.
3. **Optional `GEMINI_API_KEY`**: Gemini Vision falls back cleanly to local Hybrid OCR.
