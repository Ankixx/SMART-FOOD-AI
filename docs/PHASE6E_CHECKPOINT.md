# Phase 6E local checkpoint — 2026-12-11

Phase 6E implements APK release management, secure inspection, publication controls, website CMS, read-only public APIs, administrator screens, and actual-data charts. Phase 6F and the complete Phase 7 website were not started. The Flutter interface was unchanged. No APK was published or distributed.

## Implementation

- Releases: paginated search/filtering, draft creation, binary upload with browser progress, extracted package/version/minimum API, size, SHA-256, signing certificate identity, debug detection, release notes/date, details and audit history. Missing metadata stays null.
- Lifecycle: draft → validated → published → archived. Validation requires production package/certificate policy and a non-debug build. Publish/recommend require a separate explicit administrator action and owner-enabled distribution. Only one release may be recommended; archival clears that recommendation. Approved downloads check the stored checksum again.
- CMS: homepage, about, features, how-it-works, download information, FAQ, contact, privacy, terms and release announcements. Supports English/Kannada/Hindi entries, search, filters, plain-text preview, draft editing, immutable revisions, publish/unpublish, safe rollback to a new draft, publication dates and audit history. Existing public snapshots remain unchanged during draft edits/rollback. Privacy and terms require an approval reference for each publication; no legal text was seeded or approved.
- Only Super Admin has the new publishing permissions. Existing administrator/customer permissions are unchanged. API authorization, CSRF, immutable auditing and revision checks remain mandatory regardless of frontend navigation.

Primary implementation files: `backend/app/api/v1/publishing.py`, `schemas/publishing.py`, `services/apk_validation.py`, `services/publishing_analytics.py`, `db/models.py`, `apps/admin-web/src/Publishing.jsx`, and `scripts/export_publishing_results.py`. Tests are in `backend/tests/test_publishing.py` and `apps/admin-web/src/Publishing.test.jsx`.

## API inventory

All paths below are relative to `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| GET / POST | `/admin/publishing/releases` | List/filter or create release drafts |
| GET | `/admin/publishing/releases/{id}` | Metadata and audit history |
| PUT | `/admin/publishing/releases/{id}/apk?expected_revision=N` | Stream raw APK bytes, inspect and retain a verified file |
| POST | `/admin/publishing/releases/{id}/actions` | Explicit validate/publish/archive/recommend action |
| GET | `/admin/publishing/releases/{id}/download` | Authorized administrator download of an inspected file |
| GET / POST | `/admin/publishing/content` | List/filter or create content drafts |
| GET / PATCH | `/admin/publishing/content/{slug}` | Detail/revisions/audit or edit a draft |
| POST | `/admin/publishing/content/{slug}/actions` | Publish/unpublish/rollback with expected revision |
| GET | `/admin/publishing/analytics` | Actual stored aggregate metrics |
| GET | `/public/content`, `/public/content/{slug}` | Published snapshots only, with locale and kind filtering |
| GET | `/public/faqs` | Published FAQs only |
| GET | `/public/content?kind=privacy`, `/public/content?kind=terms` | Published legal content, empty until reviewed and published |
| GET | `/public/releases`, `/public/releases/latest` | Approved available releases and explicitly recommended release |
| GET | `/public/releases/{id}/download` | Approved public download with integrity recheck |

Public responses use explicit field allowlists and exclude paths, administrator/customer data and configuration. Draft pages return 404; lists are empty when nothing is published; latest release returns `status=unavailable` and `release=null`. Download readiness checks stored policy, file presence and size; every download additionally hashes the file before serving it.

## Database and backup evidence

Migration `a6e91c4d8b20` extends the existing `apk_releases` and `website_contents` tables and adds immutable `website_content_revisions`. Existing release records, if any, require revalidation. Downgrade is deliberately blocked because it would discard revision history; rollback requires a verified backup.

- Verified pre-edit Git bundle: `backups/phase6e-pre-5262d02.bundle`.
- Before migration: `backups/phase6e-postgres-pre.dump`, 77,546 bytes; SHA-256 `8c02435e7c7823f46a4cd3d256ef9feddc27a1bb99ffa9c0269d69f90220038b`.
- `pg_restore --list` and full archive decoding to the null output succeeded. A restore into another server was not performed.
- Local PostgreSQL advanced from `f3b7c2a91d40` to `a6e91c4d8b20`. Counts for users, sessions, products, complaints, reports, notifications, audits, releases and website content were unchanged. The active Super Admin was preserved; `.env` checksum was unchanged.
- A PostgreSQL API test within an outer rollback transaction verified release creation, FAQ creation/publication, public snapshot reads, aggregates and the database revision-immutability trigger. All temporary records were rolled back; releases and CMS entries remained zero.

## Exact executed checks

| Check | Passed | Failed | Skipped | Deselected |
|---|---:|---:|---:|---:|
| Complete backend regression, sandboxed | 100 | 1 | 0 | 0 |
| Targeted live Open Food Facts retry with network access | 1 | 0 | 0 | 7 |
| Final focused Phase 6E backend suite | 24 | 0 | 0 | 0 |
| Final targeted unsafe/corrupt archive rejection check | 1 | 0 | 0 | 0 |
| Complete administrator Vitest suite | 20 | 0 | 0 | 0 |
| Flutter regression | 13 | 0 | 0 | 0 |

The complete backend run took 78.76 seconds; its only failure was an HTTP 503 in the live Open Food Facts integration test. The network-enabled retry passed in 2.74 seconds. Thus all 101 backend cases passed across the full run and targeted retry; there was no single 101-pass full-suite run. The final focused suite also checks the corrected publication counts when an older public snapshot has newer draft edits. Administrator lint and production build passed. Combined distinct test coverage: 134 passing cases across backend, administrator and Flutter checks.

Commands were run from Windows PowerShell:

```powershell
# backend/
.\.venv\Scripts\python.exe -m pytest -q --tb=short --basetemp=../logs/phase6e-regression-1 --junitxml=../logs/phase6e-pytest.xml
.\.venv\Scripts\python.exe -m pytest tests/test_product_intelligence.py -m live_off -q --tb=short --basetemp=../logs/phase6e-live-retry --junitxml=../logs/phase6e-live-pytest.xml
.\.venv\Scripts\python.exe -m pytest tests/test_publishing.py -q --tb=short --basetemp=../logs/phase6e-focused-final --junitxml=../logs/phase6e-focused-pytest.xml
.\.venv\Scripts\python.exe -m pytest tests/test_publishing.py::test_symlink_and_zip_bomb_rejected -q --tb=short --basetemp=../logs/phase6e-archive-final
# apps/admin-web/
npm.cmd run lint
npm.cmd run test
npm.cmd run build
# mobile/
flutter test --no-pub --reporter expanded
```

The first focused backend attempt encountered 22 fixture errors because Windows denied access to the shared pytest temp directory; workspace-local temp directories resolved that. An early focused run caught an archive separator fixture issue (21 passed, 1 failed), and a UI run caught synthetic file-input form validation in the test (6 passed, 1 failed); both were corrected and rerun. Esbuild required execution outside the sandbox. The sandboxed Flutter invocation produced no results and was interrupted before the successful external run. The PostgreSQL smoke test first rejected an invalid synthetic email domain; the corrected fixture passed with rollback. Warnings: existing Starlette test-client deprecation and the intentional duplicate-ZIP-entry rejection fixture.

## APK evidence

Inspected the existing debug APK locally using SDK Build Tools 36.0.0 and Java, without executing it:

- Package `com.smartfood.ai.smartfood_ai`, version `0.1.0`, version code `1`, minimum Android API `24`.
- Size **199,015,044 bytes**.
- SHA-256 `673b2eb424b86e977c4746ee149fc1941fd76f7efd47ec894155d9918f8c3917`.
- Signature verified (v2); certificate SHA-256 `a5492a07a17dd0b9274a3a9a91d2e208f604527c40115bf565470956191a8b10`.
- Debug build/certificate detected. Ineligible for production publication. No release record or public link was created for this APK.

The implementation follows Android's [AAPT2 manifest inspection](https://developer.android.com/tools/aapt2) and [apksigner verification](https://developer.android.com/tools/apksigner) commands. Automated lifecycle tests simulate the SDK boundary with isolated synthetic archives; these fixtures are not real signed release APKs.

## Visualizations and security

Eight PNG/SVG pairs plus a source snapshot are under `docs/results/publishing/`: total releases, release states, APK sizes, creation history, stored signature status, content publication, FAQ publication, and an explicitly unavailable download-activity panel. The real database currently contains zero releases/content/FAQs. Earlier ML, governance, support and testing exports were preserved. See [Results summary](results/RESULTS_SUMMARY.md).

Upload controls include authorization before reading, MIME and ZIP magic checks, a 250 MiB configurable maximum, streaming byte limits, a 120-second receive timeout, two inspection slots per process, bounded ZIP directory/entry counts and expansion, CRC checks, no extraction, traversal/symlink/duplicate-entry rejection, generated storage names, shell-free trusted SDK commands, 45-second tool limits, 1 MiB output caps, and a 256 MiB Java heap. Signature, expected version, approved package, approved certificate and non-debug identity are independent checks. Missing SDK configuration/tools block validation/publication. Deployment should retain storage ACLs and set proxy request/concurrency limits; this is not an OS sandbox for native SDK binaries.

## Remaining work and manual verification

Production signing/package approval and owner authorization for distribution remain Phase 8 work. `ENABLE_PUBLIC_APK_DOWNLOADS` defaults to false; the approved package/certificate settings are empty. Set the trusted SDK directory in the backend process to enable local upload inspection; `.env` was not changed. Download-completion telemetry is not implemented. Full Phase 7 public UI and Phase 6F operations remain deferred.

Authenticated manual browser verification is pending. Follow the [Phase 6E operator walkthrough](ADMIN_SETUP.md#phase-6e-release-and-content-management): create a draft, inspect upload/error states, verify debug-publication blocking, exercise CMS preview/edit/history/rollback, keep legal pages in draft, and verify other roles cannot open the new management pages.

Antigravity's earlier automated isolated functional validation is user-reported, not a browser walkthrough performed here. Its environment at `C:/Users/ASUS/.gemini/antigravity/brain/73faf67f-fd8e-4a7f-b815-bc630d620bbe/scratch/isolated_test_env/` (API 8010, admin 5184) was not recreated, reseeded, modified or deleted. The user reported 3 admins, 2 customers, 5 products, 5 reports, 8 complaints, 4 evidence images, 25 notifications, 28 audit events and eight synthetic chart pairs, with governance, support, PDF, authorization, ownership and notification workflows passing automated checks. Manual authenticated browser verification remains pending separately.

The local checkpoint commit is identified by `git log -1 --oneline` after committing this report. No push or merge into `main` is authorized or performed.
