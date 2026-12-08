# SmartFood AI — Project Progress Tracker

**Current Phase:** Phase 5 — Milestone 5B Complete → Next: Milestone 5C  
**Last Updated:** 2026-12-09

## Implemented
- **Phase 1–4**: Greenfield architecture, SQLAlchemy 2.0 ORM + Alembic migrations (`7b6d39f780b9`, `c49493d2668a`), OpenCV + Dual Hybrid OCR (`RapidOCR PP-OCRv4` + `Tesseract 5.5.3`), Knowledge Base (`knowledge_base.json`), trained ML models (`nova_tfidf_logreg` `v1.0.0`, `nutrition_rf` `v1.0.0`), Open Food Facts client & data fusion, optional consented Gemini Vision, 4-verdict recommendation engine, personalized comparison/alternatives, and grounded AI food assistant.
- **Phase 5 — Milestone 5A**: Customer auth & session APIs (`backend/app/api/v1/auth.py`), Flutter Android runner (`mobile/android/`), Material Design 3 light/dark themes, `en`/`kn`/`hi` l10n, Splash, Onboarding, Login, Register, Forgot/Reset Password.
- **Phase 5 — Milestone 5B**:
  - Backend Customer Profile, Consent, Family Profile & Multilingual APIs (`backend/app/api/v1/customer.py`, `backend/app/schemas/customer.py`, `backend/app/services/i18n.py`): `GET/PUT /customer/consents`, `GET/PUT/DELETE /customer/health-profile` (consent-gated, blood group excluded from nutrition rules), `GET/POST/PATCH/DELETE /customer/family-profiles` (IDOR protected), `GET /customer/i18n/{lang}` (`en`, `kn`, `hi`).
  - Flutter Customer App (`mobile/lib/`):
    - Typed models (`models/customer_models.dart`), `ApiClient` (`putJson`, `postMultipart`), `AppState` (active personal/family profile switching, health/family CRUD, recent scans).
    - `HomeDashboardScreen` (`screens/home_dashboard_screen.dart`): personalized welcome, active profile switcher, 8 working quick actions, recent scans.
    - `HealthProfileScreen` (`screens/health_profile_screen.dart`): explicit consent checkbox, skip option, optional age/weight/height/blood group, condition/allergy/diet/goal filter chips.
    - `FamilyProfilesScreen` (`screens/family_profiles_screen.dart`): create, edit, select active, delete family member profiles.
    - `BarcodeScannerScreen` (`screens/barcode_scanner_screen.dart`): `mobile_scanner` camera overlay, flashlight toggle, manual entry, checksum validation, 404 label-scan & manual-entry fallbacks.
    - `LabelScannerScreen` (`screens/label_scanner_screen.dart`): camera & gallery `image_picker`, preview, upload progress, optional consented Gemini Vision toggle, preserved raw OCR text + editable text correction, barcode+OCR fusion, manual entry.
    - `ProductSearchScreen` (`screens/product_search_screen.dart`) & `ProductResultScreen` (`screens/product_result_screen.dart`), wired into `MainShell` (`screens/main_shell.dart`).

## Tested
- **Offline Backend Suite (`pytest -m "not live_off" -v`)**: **40 passed in 26.69s** (37 Phases 1–4 + 5A tests + 3 Milestone 5B tests in `tests/test_customer_profiles.py` covering consent gating, health/family profile CRUD, IDOR `403`, and `en`/`kn`/`hi` i18n bundles).
- **Live Open Food Facts Integration (Phase 4 baseline)**: **1 passed in 4.22s**.
- **Flutter Analyze (`flutter analyze --no-fatal-infos`)**: `0 errors`, `0 warnings`, `16 info` (`flutter/material.dart` deprecation info in Flutter 3.50.2).
- **Flutter Widget Tests (`flutter test`)**: **4/4 passed** (onboarding→login→register, `AppL10n` `en`/`kn`/`hi`, `VerdictBadge`, and Milestone 5B `HomeDashboardScreen`, `HealthProfileScreen`, `FamilyProfilesScreen`, `ProductSearchScreen`, `ProductResultScreen`).
- **Android Debug APK (`flutter build apk --debug`)**: **Succeeded** (`mobile/build/app/outputs/flutter-apk/app-debug.apk`, `176,601,073` bytes, SHA-256 `E0D8E351344868D720A973E0D413FBB4CB351EB1431108337517DBC3CF750CB4`).

## Partially working
- **PostgreSQL 19 live DB migration**: PostgreSQL 19.0 is running on port `5432` and Alembic PostgreSQL DDL generation passes (`7b6d39f780b9` → `c49493d2668a`); run `scripts/setup_postgres_local.ps1` locally to configure `backend/.env`.
- **Flutter Customer Mobile App (`mobile/`)**: Milestones 5A–5B screens & debug APK build verified; Milestones 5C–5E (AI Assistant UI, Comparison/Alternatives UI, Grocery/Bill Estimate PDF, Food Analysis PDF Reports, Complaint Builder/PDF/Tracker, Notifications, Account Deletion UI) are next.

## Pending
- **Milestone 5C**: Flutter AI Food Assistant chat, Product Comparison, and Healthier Alternatives screens.
- **Milestone 5D**: Backend & Flutter Grocery Lists + INR Bill Estimate PDF (`ReportLab`), Food Analysis PDF Reports, Complaint Builder/PDF Export/Tracker, History & Favorites.
- **Milestone 5E**: Full Multilingual screen wiring, Notifications & Preferences, Privacy & Account Deletion UI.
- **Milestone 5F**: End-to-end integration tests & emulator/device smoke test.
- **Phases 6–10**: Admin Web Panel, Public Website, Release APK, Security/Integration Suite, Final Delivery.

## Blockers
1. **Local `backend/.env` PostgreSQL credentials not yet configured** (run `scripts/setup_postgres_local.ps1` locally).
2. **SMTP Email Provider not configured** (`smtp_not_configured` reported honestly).
3. **Optional `GEMINI_API_KEY`**: Gemini Vision falls back cleanly to local Hybrid OCR.
