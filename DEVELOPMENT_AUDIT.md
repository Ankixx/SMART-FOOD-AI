# SmartFood AI — Development & Environment Audit

**Date:** 2026-12-08  
**Project Mode:** Greenfield (built from scratch in `C:\Users\ASUS\OneDrive\Desktop\SMART-FOOD-AI`)

## 1. Local Environment Audit

| Tool / Runtime | Status | Observed Version / Details | Notes / Impact |
|---|---|---|---|
| Python | Installed | `3.12.10` (`pip 25.0.1`) | Backend `.venv` created at `backend/.venv` |
| Node.js & npm | Installed | Node `v26.13.1`, npm `11.20.0` | React + Vite + Tailwind builds verified |
| Git | Installed | `C:\Program Files\Git\cmd\git.exe` | Repository initialized on branch `main` |
| **PostgreSQL 19** | **Installed & Running** | `psql (PostgreSQL) 19.0`, TCP `127.0.0.1:5432` open | Awaiting user-configured `.env` `DATABASE_URL` credentials for live DB migration |
| **Tesseract OCR** | **Installed & Verified** | `tesseract v5.5.3.20260724` at `C:\Program Files\Tesseract-OCR\tesseract.exe` | Configured via `TESSERACT_CMD` env setting; active in hybrid OCR alongside RapidOCR |
| **Flutter & Dart SDK** | **Installed & Verified** | Flutter `3.50.2` (stable), Dart `3.14.2` at `C:\src\flutter` | Invoked via `C:\src\flutter\bin\flutter.bat` (add to PATH or restart terminal for bare `flutter`) |
| **Android Studio & SDK** | **Installed & Verified** | Android SDK `36.0.0` / `37.0`, ADB `37.0.3`, Emulator `37.3.10.0` | All Android licenses accepted; Visual Studio C++ not needed for Android APK |
| **Java JDK (Temurin 17)** | **Installed & Verified** | `Temurin-17.0.21.1+2` at `C:\Program Files\Eclipse Adoptium\jdk-17.0.21.10002-hotspot` | Configured in Flutter (`flutter doctor -v` Android toolchain check passes `[√]`); actual Android compilation/APK build pending Phase 8 |
| Docker | Not Installed | Not required since PostgreSQL 19 is installed natively | Optional |

## 2. Verified Installed Dependencies

### Backend (`backend/.venv`)
- `fastapi==0.115.12`, `uvicorn[standard]==0.34.0`
- `pydantic==2.11.1`, `pydantic-settings==2.8.1`, `email-validator==2.2.0`, `python-multipart==0.0.20`
- `sqlalchemy==2.0.39`, `alembic==1.15.2`, `psycopg[binary]==3.2.6`
- `argon2-cffi==23.1.0`, `PyJWT==2.10.1`
- `httpx==0.28.1`, `reportlab==4.3.1`
- `opencv-python==5.1.0.95`, `numpy==2.5.5`, `pandas==3.1.2`, `scikit-learn==1.9.1`, `joblib==1.6.0`, `pytesseract==0.3.13`, `rapidocr-onnxruntime==1.4.4`, `onnxruntime==1.32.0`
- `pytest==8.3.5`, `pytest-asyncio==0.26.0`

### Frontends (`apps/admin-web`, `apps/public-web`)
- `react@^19.0.0`, `react-dom@^19.0.0`, `react-router-dom@^7.4.0`
- `vite@^6.2.4`, `@vitejs/plugin-react@^4.3.4`, `tailwindcss@^4.0.17`, `@tailwindcss/vite@^4.0.17`

## 3. Architecture & Implemented Components (Phases 1–4 + Milestones 5A–5B)

1. **Centralized Backend (`backend/`)**: FastAPI app with OpenAPI (`/api/v1/openapi.json`), `/api/v1/health`, `/api/v1/health/ready`, `/api/v1/auth/*` (registration, login with lockout, JWT refresh rotation, logout, session revocation, verification/reset, account deletion), `/api/v1/customer/*` (privacy consents, optional health profile, family profiles CRUD, `en`/`kn`/`hi` i18n bundles), `/api/v1/analysis/*`, `/api/v1/products/*`, and `/api/v1/recommendations/*`.
2. **Database Schema & Migrations**: SQLAlchemy 2.0 ORM (30 domain tables) + Alembic migrations `7b6d39f780b9_initial_schema.py` and `c49493d2668a_phase5_customer_features.py`.
3. **AI/ML & OCR**: OpenCV preprocessing + Dual Hybrid OCR (`RapidOCR PP-OCRv4` + `Tesseract 5.5.3`) + `nova_tfidf_logreg` `v1.0.0` & `nutrition_rf` `v1.0.0` trained on 2,432 Open Food Facts (`ODbL v1.0`) products.
4. **Customer Android App (`mobile/`, Milestones 5A–5B)**: Flutter 3.50.2 Android runner + NDK `28.2.13676358` + CMake `3.22.1`, Material 3 light/dark theme, `en`/`kn`/`hi` l10n, `ApiClient` (JSON + multipart + JWT refresh), `AppState`, Splash, Onboarding, Auth screens, `MainShell`, `HomeDashboardScreen`, `HealthProfileScreen`, `FamilyProfilesScreen`, `BarcodeScannerScreen`, `LabelScannerScreen`, `ProductSearchScreen`, `ProductResultScreen`, and verified debug APK build.
5. **Admin Web (`apps/admin-web/`) & Public Web (`apps/public-web/`)**: Phase 1 scaffolds ready for Phases 6–7.

## 4. Executed Test & Verification Results

- **Offline Backend Suite (`pytest -m "not live_off" -v`)**: **40 passed in 26.69s** (isolated SQLite test DB).
- **Live Open Food Facts Integration (`pytest -m "live_off" -v`)**: **1 passed in 4.22s** (Phase 4 baseline).
- **Alembic PostgreSQL DDL & SQLite Upgrades (`7b6d39f780b9` → `c49493d2668a`)**: Exited `0`.
- **Flutter Analyze & Widget Tests (`mobile/`)**: `flutter analyze --no-fatal-infos` reported `0 errors`, `0 warnings`, `16 info`; `flutter test` passed **4/4 tests**.
- **Android Debug APK (`flutter build apk --debug`)**: **Built successfully** at `mobile/build/app/outputs/flutter-apk/app-debug.apk` (`176,601,073` bytes, SHA-256 `E0D8E351344868D720A973E0D413FBB4CB351EB1431108337517DBC3CF750CB4`).
- **ML Evaluations (Held-Out Test Splits, 0 leakage)**: `nova_tfidf_logreg` `v1.0.0` Accuracy `0.8631` (Macro F1 `0.8410`); `nutrition_rf` `v1.0.0` Accuracy `0.8090` (Macro F1 `0.8082`).

## 5. Next Priority (Milestone 5C)
- Tracked against [REQUIREMENTS_TRACEABILITY.md](file:///c:/Users/ASUS/OneDrive/Desktop/SMART-FOOD-AI/docs/REQUIREMENTS_TRACEABILITY.md) (REQ-01 through REQ-34).
- Implement Flutter AI Food Assistant chat, Product Comparison, and Healthier Alternatives screens (Milestone 5C), followed by Grocery/Bill Estimate PDF, Food Analysis PDF Reports, and Complaints (Milestone 5D).
