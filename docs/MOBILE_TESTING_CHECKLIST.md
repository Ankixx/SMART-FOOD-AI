# Physical Android testing checklist

**Status:** Preparation complete; physical-device testing has not started.

**Source checkpoint:** `integrate/mobile-and-admin` base `a78666a`; follow-up privacy/PDF fixes are included in this build.

**APK:** `mobile/build/app/outputs/flutter-apk/app-debug.apk`

**Built API URL:** `http://192.168.29.212:8000/api/v1` (Wi-Fi address rechecked on 2026-12-12; recalculate before any LAN test)

**Direct Chrome download:** unavailable; the local APK server on port 8085 is not running. Use the local APK file or start the approved local transfer workflow when a phone is ready.

**Phone connectivity check:** `http://192.168.29.212:8000/api/v1/health/ready` (expect `{"status":"ready","database":"connected","database_error":null}`)

## Preparation evidence

- [x] Branch and base checkpoint verified; follow-up source changes were present during the APK build.
- [x] Backend listening on the current Wi-Fi IPv4 `192.168.29.212:8000`; `/api/v1/health/ready` reported `ready` and database `connected`.
- [x] `/api/v1/health` returned `ok`; PostgreSQL was queried read-only.
- [x] `/api/v1/analysis/models` reported active NOVA and nutrition models at `v1.0.0`; RapidOCR and Tesseract were available.
- [x] Flutter 3.50.2, Dart 3.14.2, Android SDK/build-tools 36.0.0, Java 17 and Android licenses verified.
- [x] Fresh debug APK built from current source with `--dart-define=API_BASE_URL=http://192.168.29.212:8000/api/v1`; size **199,029,186 bytes**, SHA-256 `9AB37AB4CBAEA506633FE78323BA1892637BC5350E2837C67E0D0E91CF558321`.
- [x] APK metadata and v2 signature verified: package `com.smartfood.ai.smartfood_ai`, version `0.1.0` / code `1`, minimum API 24, target API 36, Android Debug signer. The build uses the API URL above.
- [x] Backend readiness returned `ready` / `connected`; models and OCR engines were available.
- [ ] Re-check the previously approved, Wi-Fi-only firewall rule before phone testing. No firewall settings were changed during this verification.
- [ ] Local APK-only server is not running on port 8085; no direct phone download was attempted.
- [ ] Physical Android device authorization and installation — no device was attached during this verification.
- [ ] Phone opens the health endpoint and receives the expected ready/connected response.
- [ ] Chrome downloads and installs the debug APK; phone-side download/install is not yet confirmed.
- [ ] Physical feature tests and device logs — pending.

The APK is a **debug-only** build. The debug manifest permits cleartext HTTP; do not distribute this APK or use it for production credentials. The API address can change when the laptop reconnects; check it again before testing. Re-check the previously approved temporary firewall rule before use, and remove it after testing if it remains enabled. No firewall settings were changed during this verification.

Flutter doctor reported Visual Studio missing for Windows desktop development; this does not block Android. A bare `adb` command was not on `PATH`, but the SDK's `platform-tools\adb.exe` works. Gradle emitted a future Kotlin Gradle Plugin compatibility warning for `mobile_scanner` and `share_plus`; APK build succeeded.

The first local full-download smoke test returned HTTP 200 and the expected SHA-256, then logged `ConnectionResetError [WinError 10054]` while waiting for another keep-alive request after the client closed. The temporary server was restarted with HTTP/1.0 and `Connection: close`; the repeat GET and HEAD returned HTTP 200 with the expected length/hash, `/` returned 404, and the final server log showed no exception. This was a local test-client connection-close event, not a phone test.

## Test order

Proceed one feature at a time. Use a dedicated test customer account and synthetic, non-sensitive data. Enter credentials only on the phone; never paste passwords, access tokens, private health data or document contents into chat or logs. Avoid deleting or editing existing PostgreSQL records. If account registration would create a new record, stop and confirm that a dedicated test account is acceptable.

Before feature 1, re-check the laptop's current Wi-Fi IPv4 address and open the health endpoint above from the phone. The direct APK server is currently stopped; use the local APK file through an authorized transfer method, and do not assume the previous address or start a broader firewall rule. The APK is about 190 MiB; leave at least 300 MiB free. If Android asks to allow installs from Chrome, enable that permission only if comfortable and turn it off again after installation. Do not bypass a warning you do not recognize; report the exact text. Once installed, proceed to Authentication only.

### 1. Authentication — next

- [ ] Open SmartFood AI and choose sign-in, or registration only after approval to create a dedicated test account.
- [ ] Sign in with a customer account (not an administrator account).
- [ ] Confirm the home screen appears and remains signed in after closing/reopening the app.
- [ ] Sign out and confirm protected customer screens require authentication again.
- [ ] Record the screen, approximate time, and exact non-sensitive error text if a step fails. Do not report credentials.

### 2. Barcode scanner

- [ ] Open Scan and grant camera permission only when prompted.
- [ ] Scan a real packaged product barcode; verify the recognized code and returned product identity.
- [ ] If the product is not in the live catalog or the network is unavailable, record that result rather than treating missing data as a scan failure.

### 3. Label OCR

- [ ] Photograph a clear ingredient and nutrition label using a synthetic/test product where possible.
- [ ] Review the recognized text against the label; note omissions or substitutions without editing the original evidence.
- [ ] Record camera, upload, or OCR errors and whether retry is offered.

### 4. Nutrition and analysis results

- [ ] Open the analysis result and compare displayed facts with the test label.
- [ ] Confirm unknown nutrients remain unavailable rather than becoming zero.
- [ ] Check that OCR-derived values are identified as provisional and ML classifications retain their explanatory limitations.

### 5. Purchase recommendations

- [ ] Evaluate the scanned product with the intended test profile.
- [ ] Check that the verdict is one of the four supported verdicts and its reasons/uncertainty are visible.
- [ ] Record incomplete-data or profile-selection behavior; do not treat the result as a medical or safety certification.

### 6. Family profiles

- [ ] Create a synthetic family profile only with approval to save a new test record.
- [ ] Switch between the test profile and primary profile; check that each selected profile is shown.
- [ ] Confirm a profile can be edited/deleted only if it is the test profile created for this run.

### 7. Saved products

- [ ] Save the scanned test product.
- [ ] Open the saved-products library and confirm it is present after navigating away and back.
- [ ] Remove only the test product and confirm the list updates.

### 8. Grocery lists and purchase estimate

- [ ] Create a clearly named test list and add the scanned product.
- [ ] Enter a manual price and quantity; change quantity and verify the estimate updates.
- [ ] Leave an unknown price blank and verify it is not shown as zero or invented.
- [ ] Export the PDF and confirm it is described as a purchase estimate, not a retailer invoice.

### 9. Reports

- [ ] Generate a report only for the test scan.
- [ ] Open or share the PDF using an on-device target; check that unrelated account or health information is not exposed.
- [ ] Record download, file-open or share errors.

### 10. Complaints

- [ ] Create a test complaint only with approval to create a new database record; use synthetic product details and a non-sensitive test image.
- [ ] Confirm it is an internal report and inspect its status/tracking view.
- [ ] Do not claim submission to a regulator or government authority.

### 11. Notifications

- [ ] Open notifications and inspect a test notification if one exists.
- [ ] Mark it read and confirm the read state changes after refresh/navigation.
- [ ] Do not mark unrelated existing notifications read.

### 12. SmartFood Copilot

- [ ] Ask a bounded question about the current test product or a named ingredient.
- [ ] Confirm the response is grounded in available product context and does not invent missing facts.
- [ ] Try a medical-advice question and confirm the app keeps its stated boundary.

### 13. Wellness features

- [ ] Use only synthetic documents or health data that the test participant explicitly consents to process.
- [ ] Try medicine, lab-report or wellness extraction one workflow at a time.
- [ ] Check extracted values against the sample, preserve unavailable values, and confirm the result is not presented as diagnosis or treatment advice.
- [ ] Do not upload real medical records unless the user explicitly chooses to do so.

## Error and log capture

During each approved device test, note the feature, local time, screen/action, expected result, actual result and exact error/status text. Capture a screenshot only if it contains no credentials or private health data. Backend startup and request logs are under `logs\backend-8000.*.log`.

When a device is authorized, capture only the app process logcat to a local ignored `logs\mobile-testing\` file for the duration of a test; do not clear the device's existing log buffer. Review/redact identifiers, tokens and personal data before sharing any excerpt. No physical-device logcat has been captured yet.

## Results record

The [preparation status chart (PNG)](results/mobile-testing/preparation_status.png), [SVG](results/mobile-testing/preparation_status.svg) and [machine-readable snapshot](results/mobile-testing/snapshot.json) record preparation only. Update this checklist after each feature is actually tried; keep automated checks, browser/API checks and physical-device observations distinct.

After feature testing, stop the temporary APK server and backend, then remove only firewall rule `SmartFoodMobileTesting20261211`. Keep the Windows Firewall enabled.
