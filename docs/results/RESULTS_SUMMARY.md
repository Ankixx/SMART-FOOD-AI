# Phase 6C Visual Results Summary

Generated: 2026-12-10 UTC

Figures use stored local model evaluations (`v1.0.0`), the cleaned dataset CSV (`openfoodfacts_clean.csv`), read-only PostgreSQL aggregates, and recorded test reports.

- **NOVA (`nova_tfidf_logreg` v1.0.0)**: accuracy **86.31%**, macro F1 **84.10%**.
- **Nutrition (`nutrition_rf` v1.0.0)**: accuracy **80.90%**, macro F1 **80.82%**.
- Only `v1.0.0` exists per model; version charts reflect one verified version each.
- Measured confidence history is unavailable (`Data currently unavailable.`).
- Empty runtime verdict or rule datasets appear as `Data currently unavailable.` plots.

## Exported Figures

- Accuracy: [PNG](ml/accuracy.png) | [SVG](ml/accuracy.svg)
- Macro Precision: [PNG](ml/macro_precision.png) | [SVG](ml/macro_precision.svg)
- Macro Recall: [PNG](ml/macro_recall.png) | [SVG](ml/macro_recall.svg)
- Macro F1: [PNG](ml/macro_f1.png) | [SVG](ml/macro_f1.svg)
- nova_tfidf_logreg confusion matrix: [PNG](ml/nova_tfidf_logreg_confusion.png) | [SVG](ml/nova_tfidf_logreg_confusion.svg)
- nova_tfidf_logreg class distribution: [PNG](ml/nova_tfidf_logreg_classes.png) | [SVG](ml/nova_tfidf_logreg_classes.svg)
- nova_tfidf_logreg training and testing split: [PNG](ml/nova_tfidf_logreg_splits.png) | [SVG](ml/nova_tfidf_logreg_splits.svg)
- nutrition_rf confusion matrix: [PNG](ml/nutrition_rf_confusion.png) | [SVG](ml/nutrition_rf_confusion.svg)
- nutrition_rf class distribution: [PNG](ml/nutrition_rf_classes.png) | [SVG](ml/nutrition_rf_classes.svg)
- nutrition_rf training and testing split: [PNG](ml/nutrition_rf_splits.png) | [SVG](ml/nutrition_rf_splits.svg)
- Food category distribution: [PNG](ml/categories.png) | [SVG](ml/categories.svg)
- Recorded recommendation verdicts: [PNG](progress/verdicts.png) | [SVG](progress/verdicts.svg)
- Rule version status: [PNG](progress/rule_status.png) | [SVG](progress/rule_status.svg)
- Rule category distribution: [PNG](progress/rule_categories.png) | [SVG](progress/rule_categories.svg)
- Rule version history: [PNG](progress/rule_version_history.png) | [SVG](progress/rule_version_history.svg)
- Measured model confidence: [PNG](ml/confidence.png) | [SVG](ml/confidence.svg)
- Recorded automated tests: [PNG](testing/automated_tests.png) | [SVG](testing/automated_tests.svg)
- Model version accuracy: [PNG](ml/version_history.png) | [SVG](ml/version_history.svg)

## Phase 6D support activity

Read-only PostgreSQL snapshot at 2026-12-10T17:42:44+00:00, migration `f3b7c2a91d40`. All dates are UTC.
The database contains 0 submitted complaints, 0 saved analysis reports and 0 in-app notifications.

Complaint status, category and workload counts exclude drafts. Pending includes submitted, under review and additional information required. Unrecognized categories are grouped under other. Workload counts pending cases by anonymous reviewer rank, with unassigned cases separate.
Daily submissions and reports use creation time. Resolution trends count audited transitions into Resolved by event date. Mean resolution time measures hours from submission to that event and is unavailable without a timed resolution. Readership uses the current read flag of stored notifications. Empty charts indicate zero recorded activity.

- Complaints by current status [PNG](support/status.png) · [SVG](support/status.svg)
- Complaints by category [PNG](support/category.png) · [SVG](support/category.svg)
- Complaints submitted by day [PNG](support/submissions.png) · [SVG](support/submissions.svg)
- Recorded resolutions by day [PNG](support/resolutions.png) · [SVG](support/resolutions.svg)
- Saved reports by creation day [PNG](support/reports.png) · [SVG](support/reports.svg)
- Notification readership [PNG](support/notifications.png) · [SVG](support/notifications.svg)
- Pending cases by anonymous reviewer [PNG](support/workload.png) · [SVG](support/workload.svg)

<!-- phase6e-start -->
## Phase 6E release and website content

Actual, all-time PostgreSQL snapshot at 2026-12-11T02:46:33+00:00; migration `a6e91c4d8b20`. No synthetic application statistics.
Stored releases: **0**. Website entries: **0**. FAQs: **0**.

Release history counts record creation by UTC date. Sizes count stored APK bytes, excluding missing files. Signature counts report stored verification outcomes, not production approval. Content/FAQ publication counts reflect public snapshots; an entry with a draft edit and an older public snapshot counts as published. Download activity is unavailable, not zero. Empty plots show the absence of stored records. No APK or CMS fixtures were inserted into the live database.

- Total application releases: [PNG](publishing/total.png) · [SVG](publishing/total.svg)
- Release status distribution: [PNG](publishing/status.png) · [SVG](publishing/status.svg)
- APK file sizes by version: [PNG](publishing/file_sizes.png) · [SVG](publishing/file_sizes.svg)
- Release records created by UTC day: [PNG](publishing/history.png) · [SVG](publishing/history.svg)
- Stored APK signature validation status: [PNG](publishing/validation.png) · [SVG](publishing/validation.svg)
- Website content publication status: [PNG](publishing/content.png) · [SVG](publishing/content.svg)
- FAQ publication status: [PNG](publishing/faq.png) · [SVG](publishing/faq.svg)
- Download activity: [PNG](publishing/downloads.png) · [SVG](publishing/downloads.svg)

Machine-readable snapshot: [snapshot.json](publishing/snapshot.json).
<!-- phase6e-end -->

## Phase 6F administrator verification

Phase 6F ran the backend offline regression (**100 passed, 1 network-dependent test deselected**), administrator lint/build and **20/20** frontend tests, and **13/13** Flutter tests. Authenticated browser checks used synthetic accounts and a temporary SQLite database; the configured PostgreSQL database was checked read-only.

- Automated suite results: [PNG](phase6f/automated_tests.png) · [SVG](phase6f/automated_tests.svg)
- Security verification coverage: [PNG](phase6f/security_verification.png) · [SVG](phase6f/security_verification.svg)
- Evidence snapshot: [snapshot.json](phase6f/snapshot.json)
- Full scope, exact commands, browser checks and remaining blockers: [Phase 6F checkpoint](../PHASE6F_CHECKPOINT.md)

## Physical Android testing preparation

The fresh debug APK and local backend/toolchain checks are verified, but no physical device is connected and no handset test has been performed. Windows still classifies Wi-Fi as Public. After explicit user approval, a temporary rule now permits only TCP 8000/8085 on the Wi-Fi interface from `192.168.29.0/24`; the firewall remains enabled. The API and APK server are bound only to the current Wi-Fi address. Phone-side reachability remains pending, and the temporary rule must be removed after testing.

- Feature-by-feature checklist: [MOBILE_TESTING_CHECKLIST.md](../MOBILE_TESTING_CHECKLIST.md)
- Preparation status: [PNG](mobile-testing/preparation_status.png) · [SVG](mobile-testing/preparation_status.svg)
- Machine-readable evidence: [snapshot.json](mobile-testing/snapshot.json)

## Enhanced family, comparison and report verification

Automated backend, Flutter and administrator regressions passed for the enhanced family/comparison/report implementation. The final debug APK was built once and signature-verified; physical-device feature testing remains separate and pending.

- Verification chart: [PNG](enhancements/enhancement_results.png) · [SVG](enhancements/enhancement_results.svg)
- Evidence snapshot: [snapshot.json](enhancements/snapshot.json)
- Implementation checkpoint: [ENHANCED_MOBILE_CHECKPOINT.md](../ENHANCED_MOBILE_CHECKPOINT.md)

## Final follow-up verification — 2026-12-12

- Backend offline suite: **109 passed, 1 live-service test deselected**, 2 warnings.
- PDF/report focused regressions: **3 passed**, covering separate family consent, chart rendering and extracted family/comparison/alternative content.
- Flutter: **13 passed**; analysis completed with 0 errors, 0 warnings and 34 informational findings.
- Administrator web: lint and production build passed; Vitest **20/20**.
- Fresh debug APK: **199,029,186 bytes**, SHA-256 `9AB37AB4CBAEA506633FE78323BA1892637BC5350E2837C67E0D0E91CF558321`, v2 debug signature verified. The current Wi-Fi API address was embedded at build time.
- No Android device is attached; no handset installation or physical feature result is claimed. The APK download server is not running.

[Current verification chart](enhancements/final_verification_status.png) · [SVG](enhancements/final_verification_status.svg) · [Machine-readable results](enhancements/snapshot.json) · [Mobile testing checklist](../MOBILE_TESTING_CHECKLIST.md)
