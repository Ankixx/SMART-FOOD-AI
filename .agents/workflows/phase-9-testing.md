---
description: Phase 9 - Complete integration, security, performance and functional testing
---

# Phase 9: Complete System Testing

1. Execute end-to-end tests across backend, PostgreSQL, ML/OCR, Flutter customer app, React admin panel, and React public website across diverse food categories, verifying multilingual (`en`, `kn`, `hi`) text preservation, bill estimate PDF generation, analysis PDF generation, and complaint PDF export/submission.
2. Run security verification: SQL injection checks, XSS protection, upload validation, rate limiting, JWT/session revocation, IDOR isolation, admin RBAC separation, and secret-leak scanning across frontend and APK builds.
3. Measure and record OCR/API latency and ML evaluation metrics honestly.
4. Fix discovered defects, re-run full test suite, and write `TEST_RESULTS.md` with only executed results. Update `PROGRESS.md` and report.
