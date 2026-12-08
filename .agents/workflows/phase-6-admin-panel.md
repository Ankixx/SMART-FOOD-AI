---
description: Phase 6 - Administrator web panel and protected management APIs
---

# Phase 6: Administrator Web Panel

1. Implement separate admin authentication, RBAC permissions, login lockout protection, optional 2FA, and immutable audit logging. Enforce strict isolation so admins cannot view plaintext passwords, server secrets, or unrestricted private health data.
2. Implement protected admin APIs for: dashboard analytics from real DB data, customer management, product/ingredient/additive/allergen management, nutrition data corrections, complaint & report management (complaint dossier review, status updates, generated analysis/complaint report oversight, anonymized exports), versioned recommendation rule management, ML model version registry, OCR/API monitoring, error logs, feature flags, announcements, APK release metadata, website content management, and DB backup/recovery.
3. Build the React + Tailwind CSS admin web panel (`apps/admin-web/`).
4. Test RBAC, customer-vs-admin route isolation, and audit logging. Update `PROGRESS.md` and report.
