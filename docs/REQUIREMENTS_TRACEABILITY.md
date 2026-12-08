# SmartFood AI — Requirements Traceability Matrix

Maps every mandatory college mini-project synopsis requirement and advanced platform requirement to its implementation phase, backend files, API endpoints, UI screens, test cases, and verified status.

**Status Legend:**
- `Verified`: Implemented, automated tests executed and passing.
- `Partial`: Backend logic/API or schema implemented; remaining UI/persistence scheduled in later phase.
- `Pending`: Scheduled for upcoming phase (not yet implemented/tested).

## 1. Customer Auth, Profiles & Privacy

| ID | Requirement | Phase | Backend Source Files | API Endpoints | UI Screens | Test Cases | Status |
|---|---|---|---|---|---|---|---|
| REQ-01 | Customer registration (name, phone, email, password) & duplicate prevention | 1, 5 (5A) | `app/core/security.py`, `app/db/models.py` (`User`), `app/api/v1/auth.py` | `POST /api/v1/auth/register` | `RegisterScreen` (`auth_screens.dart`) | `test_auth.py`, `test_security.py`, `widget_test.dart` | `Verified` (Backend & Flutter UI tested) |
| REQ-02 | Customer login, logout, JWT access + revocable refresh sessions | 1, 4, 5 (5A) | `app/core/security.py`, `app/api/v1/deps.py`, `app/api/v1/auth.py` | `POST /api/v1/auth/login`, `/refresh`, `/logout`, `/sessions` | `LoginScreen`, `MainShell` | `test_auth.py`, `test_security.py`, `test_recommendations.py`, `widget_test.dart` | `Verified` (Backend & Flutter UI tested) |
| REQ-03 | Email verification, forgot password & password reset | 1, 5 (5A) | `EmailVerificationToken` (`models.py`), `app/api/v1/auth.py` | `POST /api/v1/auth/verify-email`, `/forgot-password`, `/reset-password` | `ForgotPasswordScreen` (`auth_screens.dart`) | `test_auth.py` (SMTP blocker documented honestly) | `Partial` (Infra & UI verified; live SMTP pending config) |
| REQ-04 | Optional health profile (age, weight, height, optional blood group, conditions, allergies, diet, goals) with explicit consent & no blood-group nutritional bias | 1, 4, 5 (5B) | `HealthProfile`, `PrivacyConsent`, `app/api/v1/customer.py`, `recommendations/engine.py` | `GET/PUT/DELETE /api/v1/customer/health-profile`, `/consents` | `HealthProfileScreen` (`health_profile_screen.dart`) | `test_customer_profiles.py`, `test_recommendations.py`, `widget_test.dart` | `Verified` (Backend & Flutter UI tested) |
| REQ-05 | Family profiles with strict per-account isolation | 1, 4, 5 (5B) | `FamilyProfile`, `app/api/v1/customer.py`, `recommendations.py` | `GET/POST/PATCH/DELETE /api/v1/customer/family-profiles` | `FamilyProfilesScreen` (`family_profiles_screen.dart`), `HomeDashboardScreen` | `test_customer_profiles.py`, `test_recommendations.py`, `widget_test.dart` | `Verified` (Backend & Flutter UI tested) |
| REQ-06 | Privacy settings & customer account deletion | 1, 5 | `PrivacyConsent`, `User.deleted_at`, `app/api/v1/auth.py` | `DELETE /api/v1/auth/account`, Phase 5 `/privacy/consents` | Profile Settings (5E) | `test_auth.py::test_email_verification_password_reset_and_account_deletion` | `Partial` (Backend deletion verified; Flutter UI/consents 5E) |

## 2. Food Label Scanning, OCR, Knowledge Base & ML Analysis

| ID | Requirement | Phase | Backend Source Files | API Endpoints | UI Screens | Test Cases | Status |
|---|---|---|---|---|---|---|---|
| REQ-07 | Camera-based label scanning, gallery upload & OpenCV image preprocessing | 2, 5 (5B), 8 | `app/ocr/preprocessor.py`, `app/api/v1/analysis.py` | `POST /api/v1/analysis/label-image`, `POST /api/v1/products/fuse-image` | `LabelScannerScreen` (`label_scanner_screen.dart`) | `test_food_analysis.py`, `flutter build apk --debug` | `Verified` (Backend + Flutter APK compiled; device camera pending 5F/8) |
| REQ-08 | Hybrid OCR extraction (RapidOCR PP-OCRv4 + Tesseract 5.5.3) & manual text correction | 2, 3, 5 (5B) | `app/ocr/engine.py`, `app/services/food_analyzer.py`, `app/services/data_fusion.py` | `POST /api/v1/analysis/label-image`, `/label-text`, `POST /api/v1/products/fuse` | `LabelScannerScreen`, `ProductResultScreen` | `test_food_analysis.py`, `widget_test.dart` | `Verified` (Backend & Flutter UI tested) |
| REQ-09 | NLP/KB ingredient & nutrition extraction + missingness honesty (`null`/`unavailable`) | 2 | `app/ml/knowledge_base.py`, `app/ml/nutrition_parser.py`, `app/data/knowledge_base.json` | `POST /api/v1/analysis/label-text`, `GET /api/v1/analysis/knowledge-base/lookup` | Flutter Ingredient & Nutrition Tabs | `test_food_analysis.py` (6 food categories, corruption/null checks) | `Verified` (Backend); UI Phase 5 |
| REQ-10 | INS & E-number additive recognition with neutral purpose explanations | 2 | `app/ml/knowledge_base.py`, `app/data/knowledge_base.json` | `POST /api/v1/analysis/label-text`, `GET /api/v1/analysis/knowledge-base/lookup` | Flutter Additives Breakdown | `test_food_analysis.py::test_allergen_deduplication_and_precautionary_separation` | `Verified` (Backend); UI Phase 5 |
| REQ-11 | Allergen identification, deduplication, explicit vs precautionary (`May contain`) separation & vegan/veg screening | 2 | `app/ml/knowledge_base.py` | `POST /api/v1/analysis/label-text`, `/label-image` | Flutter Allergen Alert Card | `test_food_analysis.py::test_allergen_deduplication_and_precautionary_separation`, `test_non_vegetarian_detection_and_uncertain_vegan_additives` | `Verified` (Backend); UI Phase 5 |
| REQ-12 | ML Model 1: NOVA Classification (TF-IDF + Logistic Regression) | 2 | `app/ml/collect_dataset.py`, `app/ml/train_models.py`, `app/ml/model_registry.py` | `POST /api/v1/analysis/label-text`, `GET /api/v1/analysis/models` | Flutter NOVA Badge & Explanation | Trained on ODbL OFF data (Acc `0.8631`, Macro F1 `0.8410`); `test_food_analysis.py` | `Verified` (Backend/ML); UI Phase 5 |
| REQ-13 | ML Model 2: Nutritional Quality Grade A–E (Random Forest) | 2 | `app/ml/train_models.py`, `app/ml/model_registry.py` | `POST /api/v1/analysis/label-text`, `GET /api/v1/analysis/models` | Flutter Grade Badge | Trained on ODbL OFF data (Acc `0.8090`, Macro F1 `0.8082`); `test_food_analysis.py` | `Verified` (Backend/ML); UI Phase 5 |

## 3. Product Intelligence, Data Fusion & Vision

| ID | Requirement | Phase | Backend Source Files | API Endpoints | UI Screens | Test Cases | Status |
|---|---|---|---|---|---|---|---|
| REQ-14 | Barcode scanning, format/checksum validation & Open Food Facts lookup + caching | 3, 5 (5B), 8 | `app/services/barcode.py`, `app/services/openfoodfacts.py`, `app/api/v1/products.py` | `GET /api/v1/products/barcode/{barcode}` | `BarcodeScannerScreen` (`barcode_scanner_screen.dart`) | `test_product_intelligence.py` (mocked + `live_off`), `flutter build apk --debug` | `Verified` (Backend + Flutter APK compiled; device camera pending 5F/8) |
| REQ-15 | Product name, brand & category search + manual food label entry | 3, 5 (5B) | `app/services/openfoodfacts.py`, `app/services/product_intelligence.py` | `GET /api/v1/products/search`, `POST /api/v1/products/manual` | `ProductSearchScreen`, `LabelScannerScreen` | `test_product_intelligence.py`, `widget_test.dart` | `Verified` (Backend & Flutter UI tested) |
| REQ-16 | Validated multi-source data fusion, variant guards, conflict flags & field-level provenance | 3 | `app/services/data_fusion.py`, `app/api/v1/products.py` | `POST /api/v1/products/fuse`, `POST /api/v1/products/fuse-image` | Flutter Source & Conflict Details | `test_product_intelligence.py::test_data_fusion_success_conflict_detection_and_variant_mismatch` | `Verified` (Backend); Flutter UI Phase 5 |
| REQ-17 | Optional consented Gemini Vision with local OCR fallback | 3 | `app/services/gemini_vision.py`, `app/api/v1/products.py` | `POST /api/v1/products/fuse-image` | Flutter Vision Consent Prompt | `test_product_intelligence.py::test_gemini_vision_consent_and_image_fusion` | `Verified` (Backend/Consent); UI Phase 5 |

## 4. Personalized Purchase Recommendations, Comparison & Assistant

| ID | Requirement | Phase | Backend Source Files | API Endpoints | UI Screens | Test Cases | Status |
|---|---|---|---|---|---|---|---|
| REQ-18 | Four-verdict personalized purchase recommendation engine with uncertainty, evidence & 12-part explanations | 4, 5 (5B) | `app/recommendations/engine.py`, `app/recommendations/rules_config.py`, `app/api/v1/recommendations.py` | `POST /api/v1/recommendations/evaluate`, `/evaluate-saved-profile` | `ProductResultScreen` (`product_result_screen.dart`) | `test_recommendations.py`, `widget_test.dart` | `Verified` (Backend & Flutter UI tested) |
| REQ-19 | Personalized product comparison (fairness guard on incompatible bases/incomplete data) | 3, 4, 5 | `app/services/product_intelligence.py`, `app/recommendations/personalized_tools.py` | `POST /api/v1/products/compare`, `POST /api/v1/recommendations/compare` | Flutter Product Comparison Screen | `test_product_intelligence.py`, `test_recommendations.py` | `Verified` (Backend); Flutter UI Phase 5 |
| REQ-20 | Personalized healthier product alternatives from real category data (no invented prices/availability) | 3, 4, 5 | `app/services/product_intelligence.py`, `app/recommendations/personalized_tools.py` | `GET /api/v1/products/{id}/alternatives`, `POST /api/v1/recommendations/alternatives` | Flutter Alternatives Tab | `test_product_intelligence.py`, `test_recommendations.py` | `Verified` (Backend); Flutter UI Phase 5 |
| REQ-21 | Grounded local-first AI food assistant (with medical advice boundary) | 4, 5 | `app/recommendations/assistant.py`, `app/api/v1/recommendations.py` | `POST /api/v1/recommendations/assistant` | Flutter AI Food Assistant Chat | `test_recommendations.py::test_grounded_ai_assistant_and_medical_boundary` | `Verified` (Backend); Flutter UI Phase 5 |

## 5. Synopsis Customer Deliverables: Reports, Bill Generation, Complaints & Multilingual

| ID | Requirement | Phase | Backend Source Files | API Endpoints | UI Screens | Test Cases | Status |
|---|---|---|---|---|---|---|---|
| REQ-22 | Scan history, saved products & customer notifications | 1, 4, 5 | `Scan`, `SavedProduct`, `Notification` (`models.py`), `recommendations.py` | `GET /api/v1/recommendations/history`, Phase 5 `/saved`, `/notifications` | Flutter History, Saved & Notifications | `test_recommendations.py` (history IDOR); Phase 5 tests | `Partial` (History API verified; Saved/Notif Phase 5) |
| REQ-23 | PDF food analysis report generation & download (ReportLab; hides unnecessary sensitive health details) | 5, 8 | Phase 5 `app/services/pdf_reports.py` | `GET /api/v1/reports/scans/{scan_id}/pdf` | Flutter PDF Download & Share | Phase 5 PDF tests | `Pending` |
| REQ-24 | **Bill Generation**: Grocery basket with products, quantities, manual/verified prices, subtotal/total & downloadable PDF purchase estimate (never official invoice) | 5, 8 | `GroceryList`, `GroceryListItem` (`models.py` + Phase 5 Alembic migration), `pdf_reports.py` | `GET/POST/PATCH/DELETE /api/v1/grocery-lists/*`, `GET /api/v1/grocery-lists/{id}/bill-pdf` | Flutter Grocery Basket & Bill Estimate Screen | Phase 5 bill calculation & PDF tests | `Pending` |
| REQ-25 | **Complaint Reporting**: Structured food complaints (product, barcode, label images, concerns, evidence), downloadable PDF complaint export, internal submission & status tracking (no false govt submission claim) | 5, 6 | `Complaint` (`models.py`), Phase 5 `complaints` router & `pdf_reports.py` | `POST/GET /api/v1/complaints`, `GET /api/v1/complaints/{id}/pdf` | Flutter Complaint Builder & Tracker; Admin Complaint Review | Phase 5 & Phase 6 complaint tests | `Pending` |
| REQ-26 | **Multilingual Support** (`en`, `kn`, `hi`, extensible): localized UI & translated summaries preserving original label text | 5 (5A, 5B, 5E), 7, 9 | `app/services/i18n.py`, `mobile/lib/core/l10n.dart` | `GET /api/v1/customer/i18n/{lang}`, `PATCH /api/v1/auth/me` | Flutter Language Switcher + `AppL10n` | `test_customer_profiles.py`, `widget_test.dart` (`AppL10n` `en`/`kn`/`hi`) | `Partial` (Backend i18n API & Flutter core l10n verified; full screens 5E) |

## 6. Administrator Web Panel & Governance

| ID | Requirement | Phase | Backend Source Files | API Endpoints | UI Screens | Test Cases | Status |
|---|---|---|---|---|---|---|---|
| REQ-27 | Separate secure admin auth, RBAC, lockout protection, optional 2FA & immutable audit logs | 1, 4, 6 | `deps.py` (`require_admin_user`), `AuditLog`, Phase 6 `admin_auth` router | `POST /api/v1/admin/auth/login`, `/2fa` | Admin Login & Audit Logs (`apps/admin-web/`) | `test_recommendations.py` (401/403 RBAC + audit log); Phase 6 tests | `Partial` (RBAC deps & AuditLog verified; Admin auth/UI Phase 6) |
| REQ-28 | Admin product, ingredient, additive, allergen & nutrition correction management | 6 | `products`, `ingredients`, `additives`, `allergen_references`, `nutrition_corrections` | `/api/v1/admin/products/*`, `/kb/*`, `/corrections/*` | Admin Catalog & KB Manager | Phase 6 admin tests | `Pending` |
| REQ-29 | Admin analysis rule management (versioned, validated, auditable, rollback) | 4, 6 | `app/recommendations/rules_config.py`, `recommendations.py` | `GET/POST /api/v1/recommendations/rules`, `/{tag}/activate` | Admin Rules Version Manager | `test_recommendations.py` (admin create/audit); Phase 6 UI tests | `Partial` (Backend versioned API verified; Admin UI Phase 6) |
| REQ-30 | **Admin Report & Complaint Management** (complaint dossier review, customer analysis/bill report oversight, anonymized analytics exports) | 6 | `Complaint`, `Scan`, `Recommendation`, `AuditLog` | `/api/v1/admin/complaints/*`, `/api/v1/admin/reports/*` | Admin Complaints & Reports Dashboard | Phase 6 admin tests | `Pending` |
| REQ-31 | Admin ML model versions, OCR/API/error monitoring, feature flags, announcements, APK releases, website CMS & backups | 2, 6 | `model_registry.py`, `MLModelVersion`, `FeatureFlag`, `Announcement`, `ApkRelease`, `WebsiteContent`, `scripts/` | `/api/v1/admin/ml/*`, `/monitoring/*`, `/flags`, `/releases`, `/backups` | Admin Dashboard, System Ops & Release Manager | Phase 6 admin tests | `Pending` |

## 7. Public Website, Android APK & End-to-End Verification

| ID | Requirement | Phase | Backend / Repo Files | API Endpoints | UI Screens | Test Cases | Status |
|---|---|---|---|---|---|---|---|
| REQ-32 | Responsive public website (Home, About, Objectives, Features, How It Works, AI/ML Overview, Screenshots, APK Download, Release Notes, Install Guide, FAQ, Team, Contact, Privacy, Terms) | 7 | `apps/public-web/`, `WebsiteContent`, `ApkRelease` | `GET /api/v1/public/content`, `/releases/latest` | Public Web (`apps/public-web/`) | Phase 7 & Phase 9 link/API tests | `Pending` (Phase 1 shell built) |
| REQ-33 | Verified Android APK build (debug + local release signing config, SHA-256 checksum, runtime `API_BASE_URL`, native camera/barcode/PDF/share) | 8 | `mobile/`, `ApkRelease` | `GET /api/v1/public/apk/latest/download` | Flutter Android App & Public Download Page | Phase 8 APK build + device/emulator tests | `Pending` (Toolchain verified; build Phase 8) |
| REQ-34 | PostgreSQL 19 live migration, security hardening checks (SQLi, XSS, IDOR, upload abuse, rate limiting, secret scanning) & `TEST_RESULTS.md` | 9, 10 | `backend/alembic/`, `scripts/backup_postgres.ps1` | All endpoints | All apps | Phase 9 security & integration test suite | `Pending` (Alembic DDL & SQLite tests pass; live PG pending `.env`) |
