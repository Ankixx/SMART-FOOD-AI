---
description: Phase 8 - Android APK build, release signing setup and native functionality testing
---

# Phase 8: Android APK Build & Native Testing

1. Configure Flutter runtime/build API base URL (never hardcoded localhost in release), camera & storage permissions, barcode scanning, gallery picking, PDF save/share, network error handling, and session persistence.
2. Build a real debug APK (`flutter build apk --debug`) and compute its SHA-256 checksum; configure release signing strictly via local environment/keystore variables (never committed).
3. Publish verified APK metadata & artifact to the backend release manager and public website download page.
4. Test on a physical Android device or emulator if available; explicitly document any untested native hardware paths if unavailable. Update `PROGRESS.md` and report.
