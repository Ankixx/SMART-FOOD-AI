# Faculty demonstration guide — 12 December 2026

## Start and stop
Double-click START-DEMO.bat in the project root. It preserves existing listeners and starts only missing managed services. STOP-DEMO.bat stops only recorded processes whose executable and creation time still match; PostgreSQL and saved data remain untouched. Current services are intentionally running. Start was tested with existing services; Stop was syntax-reviewed, not executed because physical testing needs the services available. No firewall settings were changed. Both devices must be on the same trusted Wi-Fi; phone reachability remains unverified.

- APK: http://192.168.1.23:8085/smartfood-ai-debug.apk
- API documentation: http://192.168.1.23:8000/api/v1/docs
- Readiness: http://192.168.1.23:8000/api/v1/health/ready
- Admin on this computer: http://localhost:5174

The APK embeds 192.168.1.23. If the computer address changes, do not present the old URL as working; restore the address or deliberately update launch configuration and rebuild. Admin is intentionally available on this computer only. Use an existing authorized administrator account; no credentials are included here.

## Verified artifact
Debug APK: mobile/build/app/outputs/flutter-apk/app-debug.apk
Size: 199126903 bytes.
SHA-256: B8BF28C853565AAC9B1CDA90CEA4D7C9E076A1866706728C45AB3C068B179269
Android apksigner verification passed using v2, one signer. Full HTTP download matched the local checksum. Download server returns 404 for its root and serves only the APK. This is a debug demonstration build, not a production release. No rebuild was performed for this documentation milestone.

## Automated evidence
- Offline backend: 113 passed, 1 live Open Food Facts test deselected, two warnings. Run before final OCR edits; subsequent affected OCR/upload/medicine suite: 14 passed.
- Corrected upload suite: 6 passed.
- Final Flutter suite: 16 passed. Analysis: zero errors/warnings, 34 informational deprecations.
- Administrator: 20 passed; lint and production build passed.
- PostgreSQL 19 smartfood_ai readiness confirmed. Synthetic API integration ran against the actual PostgreSQL schema within rollback-only transactions: customer registration appeared in Admin Customers; customer report opened in admin and exported as PDF; report notification reached the customer; customer complaint appeared in admin and was changed to Under review; customer notifications were checked. Both workflows passed. These exercised the APIs used by mobile/admin, not physical UI interactions. No synthetic records were retained.
- An initial reuse of an isolated-unit-test assertion failed because it assumed global notification totals in an empty database. Replaced it with checks scoped to the synthetic customer and record IDs; the transaction was rolled back. Existing records were preserved.
- Existing automated coverage checks family allergy isolation, no forced winner, incompatible nutrition bases, alternatives, chart/PDF output and complaint/report ownership. Flutter verifies enhanced comparison navigation from dashboard, account shell, legacy wrapper, saved products and product results, plus narrow scanner layout. Source inspection confirmed other comparison routes target ProductComparisonScreen.

## OCR measurements
Synthetic 1800 x 2400 JPEG, 148873 bytes: biscuit first call 25.294s before / 4.134s after; warm call 8.306s before / 2.112s after (74.6% reduction). Identical extracted text. Synthetic medicine direct OCR: 29.521s baseline / 13.874s optimized. Front packaging: 5.082s baseline / 4.400s optimized. Runs had differing system load and are illustrative, not a controlled real-label accuracy benchmark.
Actual HTTP upload plus food-analysis endpoint: medicine-text fixture 12.760s; front fixture 4.684s; both HTTP 200. These are not authenticated medicine-endpoint timings. The baseline-extra file's HTTP rows also used the optimized running server and must not be interpreted as before/after HTTP measurements.
Optimization reuses the engine, serializes shared inference, avoids a second strong-result full-frame pass, eliminates duplicate Tesseract inference, bounds Tesseract to 12s and recovery/region scheduling to 20s, and moves OCR off the async event loop. A running native inference can exceed the scheduling budget; it is not a hard cancellation guarantee. Small-print preprocessing is preserved. Upload timeouts cover response body completion, with 60s for OCR endpoints. Data stays provisional.

## Demonstration cases and expected outputs
| Case | Sample input and action | Expected result | Physical status |
|---|---|---|---|
| Registration | New synthetic demo email and phone; register on phone, search Admin Customers | Same customer visible; no password exposed | Pending |
| Back-label | Clear Bourbon biscuit ingredients/nutrition/expiry image, camera then gallery | Loading state, provisional OCR; missing fields unavailable; retry possible | Pending |
| Front packaging | Biscuit front showing brand/variant/quantity | Candidate selection, never silently merge formulations; request back label for missing nutrition | Pending |
| Medicine | Diclofenac Diethylamine, Virgin Linseed Oil, Menthol and Methyl Salicylate gel | Printed text populates search; strength/formulation must be verified; no invented uses or dosage | Pending |
| Comparison selection | Open Compare from dashboard, account, result and saved products | Enhanced selector: barcode, camera/gallery label, manual entry, search, saved/history | Pending |
| Nutrition comparison | Two products with per-100g facts | Side-by-side nutrients/charts, estimated grades/NOVA, reasons and missing data | Pending |
| Incompatible data | One per-100ml product versus per-100g product | No unsupported ranking | Pending |
| Family | Consented wheat-allergic profile; two wheat-containing biscuits | Allergy warnings remain visible; no forced safe winner | Pending |
| Alternatives | Product with known category and sufficient comparable data | Real alternatives or explicit unavailable result | Pending |
| PDF report | Export completed comparison/report | Readable PDF with charts, family results and limitations; admin can review permitted report | Pending |
| Complaint | Synthetic damaged-seal complaint with evidence | Admin review changes status; customer notification; no claim of government submission | Pending |
| Copilot | Ask about scanned sugar, then a follow-up; repeat in en/kn/hi | Grounded local responses, retained context where supported, allergy constraints preserved | Pending |
| Small screen | Narrow phone, scanner Barcode/Manual/Search | Single-line labels without overflow | Pending |

Check each row on the actual phone and record the date/result. No attached Android device was found. Camera/gallery behavior, phone networking, real-label OCR accuracy, authenticated browser walkthrough and multilingual conversational quality remain pending. Do not report them as passed.

## Optional Gemini setup
Current state: key absent; ENABLE_GEMINI_ASSISTANT=false and ENABLE_GEMINI_VISION=false. Live provider calls were not verified. Local fallback remains available.
In backend/.env only, set GEMINI_API_KEY to your private provider key. Set ENABLE_GEMINI_ASSISTANT=true to enable consented conversational requests. Enable ENABLE_GEMINI_VISION=true only if external image processing is desired. Keep the file ignored by Git; never put keys in Flutter, Vite variables, screenshots or this guide. Restart using STOP-DEMO then START-DEMO. Grant the relevant explicit consent in the application and verify an actual provider response before claiming live AI. Revoke consent to verify local fallback. For failure, check server logs without copying credentials into reports. Exact medicine uses/Indian approvals remain unavailable without a reliable formulation-specific clinical source; RxNorm terminology alone is insufficient.

## Network change during final verification
The active computer IPv4 changed to 10.96.247.85. Current launch scripts use this address. Current URLs supersede the earlier measurement URLs:
- APK: http://10.96.247.85:8085/smartfood-ai-debug.apk
- Backend: http://10.96.247.85:8000/api/v1/docs
- Admin: http://localhost:5174
The unchanged APK defaults to the previous address. Before signing in, open API Server Address and enter http://10.96.247.85:8000/api/v1; test and save it. Sign out first if necessary. No APK rebuild is needed. Future network changes require updating the script address and this runtime setting. Phone access remains dependent on shared network reachability.

Final network update: services restarted at 10.96.247.85; START/STOP management exercised successfully after fixing empty process-record handling. APK unchanged: set API Server Address to http://10.96.247.85:8000/api/v1 before login. Earlier statements that Stop was not executed are superseded.
