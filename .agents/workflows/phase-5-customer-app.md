---
description: Phase 5 - Customer Android application, authentication, profiles and customer features
---

# Phase 5: Customer Application (Flutter & Backend Customer APIs)

1. Complete customer auth & session APIs (registration with name, phone, email, password; email verification; login; JWT refresh/revocation; forgot/reset password; privacy settings; account deletion; logout).
2. Complete customer domain APIs: optional health profile with consent, family profiles, scan history, saved products, grocery basket & bill generation (manual/verified unit prices, accurate subtotal/total, downloadable ReportLab PDF purchase estimate — never an official retailer invoice), ReportLab PDF food analysis reports, structured complaints (product, barcode, label images, concerns, evidence upload, downloadable PDF complaint export, internal submission & statuses — never claiming government submission), notifications, and multilingual support (`en`, `kn`, `hi`, extensible, preserving original label text).
3. Add Alembic migration for Phase 5 extensions (grocery item unit price, currency, price source, user preferred language).
4. Build the Flutter & Dart customer mobile app covering all required screens: splash, onboarding, auth flows, dashboard, language switcher (`en`/`kn`/`hi`), profile & health/family profiles, barcode & camera/gallery label scanners, manual entry & OCR text correction, analysis & 4-verdict breakdown, comparison, alternatives, AI assistant, history, saved products, grocery basket & bill estimate PDF, PDF analysis report download/share, complaint generator/PDF export/tracker, notifications, privacy, account deletion, logout.
5. Test per-account data isolation (IDOR checks), bill math, PDF generation (analysis, bill estimate, complaint), multilingual responses, and end-to-end API flows. Update `PROGRESS.md`, `DEVELOPMENT_AUDIT.md`, and `docs/REQUIREMENTS_TRACEABILITY.md`.
