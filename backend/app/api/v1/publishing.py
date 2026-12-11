"""Authenticated release/CMS management and allowlisted read-only public views."""
import asyncio
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.v1.admin import AdminPrincipal, _audit, _validate_csrf, require_permission
from app.core.config import get_settings
from app.db.models import ApkRelease, AuditLog, ContentRevision, WebsiteContent, utcnow
from app.db.session import get_db
from app.schemas.publishing import (ContentAction, ContentEdit, ContentInput, ContentKind,
                                    ReleaseAction, ReleaseInput, ReleaseStatus)
from app.services import apk_validation as apk
from app.services.publishing_analytics import publishing_metrics

router = APIRouter(prefix="/admin/publishing", tags=["administrator publishing"])
public = APIRouter(prefix="/public", tags=["public read-only"])
release_read = Depends(require_permission("releases:read"))
release_write = Depends(require_permission("releases:write"))
content_read = Depends(require_permission("content:read"))
content_write = Depends(require_permission("content:write"))
csrf = [Depends(_validate_csrf)]
_upload_slots = asyncio.Semaphore(2)


def get_row(db, model, key, lock=False):
    column = model.slug if model is WebsiteContent else model.id
    query = select(model).where(column == key)
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise HTTPException(404, "Record unavailable.")
    return row


def check_revision(row, expected):
    if row.revision != expected:
        raise HTTPException(409, "Record changed. Reload before saving.")


def commit(db, principal, request, row, action, metadata=None):
    kind = "apk_release" if isinstance(row, ApkRelease) else "website_content"
    key = str(row.id) if isinstance(row, ApkRelease) else row.slug
    _audit(db, actor=principal.user, actor_role=principal.role, action=action,
           resource_type=kind, resource_id=key, outcome="success", request=request,
           metadata=metadata, commit=False)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate version, slug or concurrent publication. Reload and retry.") from None


def history(db, kind, key):
    rows = db.scalars(select(AuditLog).where(AuditLog.resource_type == kind, AuditLog.resource_id == str(key))
                      .order_by(AuditLog.created_at.desc()).limit(200))
    return [dict(action=r.action, at=r.created_at, **r.metadata_json) for r in rows]


def availability(row):
    if not get_settings().enable_public_apk_downloads or row.status != "published" or apk.policy_error(row):
        return False
    try:
        path = apk.stored_path(row)
        return path.stat().st_size == row.file_size_bytes
    except HTTPException:
        return False


def release_view(row, admin=False):
    result = {key: getattr(row, key) for key in ("id", "version_name", "version_code", "package_name", "min_android_sdk",
              "file_size_bytes", "sha256_checksum", "release_notes", "released_at", "signature_status", "is_recommended")}
    result["download_available"] = availability(row)
    result["download_url"] = f"{get_settings().api_v1_prefix}/public/releases/{row.id}/download" if result["download_available"] else None
    if admin:
        result.update(status=row.status, revision=row.revision, created_at=row.created_at,
                      certificate_sha256=row.certificate_sha256, is_debug=row.is_debug,
                      publication_blocker=apk.policy_error(row) or (None if get_settings().enable_public_apk_downloads else "Public distribution is disabled by the owner."))
    return result


@router.get("/analytics")
def analytics(principal: AdminPrincipal = Depends(require_permission("publishing:analytics")), db: Session = Depends(get_db)):
    return publishing_metrics(db)


@router.get("/releases")
def releases(q: str = Query("", max_length=100), status: ReleaseStatus | None = None,
             limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
             principal: AdminPrincipal = release_read, db: Session = Depends(get_db)):
    query = select(ApkRelease)
    if q:
        query = query.where(ApkRelease.version_name.icontains(q, autoescape=True))
    if status:
        query = query.where(ApkRelease.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(ApkRelease.created_at.desc(), ApkRelease.id).offset(offset).limit(limit))
    return dict(total=total, items=[release_view(r, True) for r in rows])


@router.post("/releases", status_code=201, dependencies=csrf)
def create_release(payload: ReleaseInput, request: Request, principal: AdminPrincipal = release_write, db: Session = Depends(get_db)):
    approved = get_settings().apk_approved_package
    if approved and payload.package_name != approved:
        raise HTTPException(422, "Unexpected Android package identifier.")
    row = ApkRelease(id=uuid4(), **payload.model_dump(), created_by_admin_id=principal.user.id)
    db.add(row)
    commit(db, principal, request, row, "release.create")
    return release_view(row, True)


@router.get("/releases/{release_id}")
def release_detail(release_id: UUID, principal: AdminPrincipal = release_read, db: Session = Depends(get_db)):
    row = get_row(db, ApkRelease, release_id)
    return dict(**release_view(row, True), history=history(db, "apk_release", row.id))


@router.put("/releases/{release_id}/apk", dependencies=csrf)
async def upload(release_id: UUID, request: Request, expected_revision: int = Query(..., ge=1),
                 principal: AdminPrincipal = release_write, db: Session = Depends(get_db)):
    row = get_row(db, ApkRelease, release_id)
    check_revision(row, expected_revision)
    if row.status != "draft":
        raise HTTPException(409, "Only draft releases accept APK uploads.")
    if request.headers.get("content-type", "").split(";")[0] not in {"application/vnd.android.package-archive", "application/octet-stream"}:
        raise HTTPException(415, "Send the APK as a raw binary body.")
    maximum = get_settings().apk_max_upload_mb*1024*1024
    length = request.headers.get("content-length")
    if length and (not length.isdigit() or int(length) > maximum):
        raise HTTPException(413, "APK exceeds the upload limit.")
    if _upload_slots.locked():
        raise HTTPException(429, "APK inspection busy. Retry later.")
    async with _upload_slots:
        root = Path(get_settings().apk_storage_dir).resolve()
        root.mkdir(parents=True, exist_ok=True)
        path = root / f"{uuid4().hex}.apk"
        saved = False
        try:
            size = 0
            async with asyncio.timeout(120):
                with path.open("xb") as output:
                    async for chunk in request.stream():
                        size += len(chunk)
                        if size > maximum:
                            raise HTTPException(413, "APK exceeds the upload limit.")
                        output.write(chunk)
            metadata = await run_in_threadpool(apk.inspect_apk, path)
            # Re-read under a lock after inspection; concurrent edits must not win silently.
            db.expire_all()
            row = get_row(db, ApkRelease, release_id, True)
            check_revision(row, expected_revision)
            if row.status != "draft":
                raise HTTPException(409, "Release is no longer a draft.")
            if any(metadata[key] != getattr(row, key) for key in ("package_name", "version_name", "version_code")):
                raise HTTPException(422, "APK identity or version does not match the draft.")
            approved = get_settings().apk_approved_package
            if approved and metadata["package_name"] != approved:
                raise HTTPException(422, "Unexpected Android package identifier.")
            old = row.file_path
            for key, value in metadata.items():
                setattr(row, key, value)
            row.file_path = path.name
            row.is_verified = True
            row.revision += 1
            commit(db, principal, request, row, "release.upload", {"sha256": row.sha256_checksum, "signature": "verified"})
            saved = True
            if old and old != path.name:
                candidate = (root / old).resolve()
                if candidate.parent == root:
                    candidate.unlink(missing_ok=True)
            return release_view(row, True)
        except TimeoutError:
            raise HTTPException(408, "APK upload timed out.") from None
        finally:
            if not saved:
                path.unlink(missing_ok=True)


@router.post("/releases/{release_id}/actions", dependencies=csrf)
def release_action(release_id: UUID, payload: ReleaseAction, request: Request,
                   principal: AdminPrincipal = Depends(require_permission("releases:publish")), db: Session = Depends(get_db)):
    # Serialize channel changes to avoid cross-release lock-order deadlocks.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(60605)"))
    row = get_row(db, ApkRelease, release_id, True)
    check_revision(row, payload.expected_revision)
    if not payload.confirmation:
        raise HTTPException(422, "Explicit confirmation required.")
    allowed = {"validate": "draft", "publish": "validated", "archive": "published", "recommend": "published"}
    if row.status != allowed[payload.action]:
        raise HTTPException(409, "Invalid release status transition.")
    if payload.action in {"validate", "publish", "recommend"}:
        if error := apk.policy_error(row):
            raise HTTPException(409, error)
        path = apk.verified_file(row)
        # Re-run trusted SDK verification at validation and publication, including current identity policy.
        metadata = apk.inspect_apk(path)
        if any(metadata[key] != getattr(row, key) for key in metadata):
            raise HTTPException(409, "APK metadata changed; upload again.")
    if payload.action in {"publish", "recommend"} and not get_settings().enable_public_apk_downloads:
        raise HTTPException(409, "Public APK distribution requires owner approval and server configuration.")
    if payload.action == "recommend":
        others = db.scalars(select(ApkRelease).where(ApkRelease.is_recommended.is_(True), ApkRelease.id != row.id).with_for_update()).all()
        for other in others:
            other.is_recommended = False
            other.revision += 1
            _audit(db, actor=principal.user, actor_role=principal.role, action="release.unrecommend", resource_type="apk_release",
                   resource_id=str(other.id), outcome="success", request=request, commit=False)
        db.flush()
        row.is_recommended = True
    else:
        row.status = {"validate": "validated", "publish": "published", "archive": "archived"}[payload.action]
        row.is_published = row.status == "published"
        if row.status == "published":
            row.released_at = utcnow()
        if row.status == "archived":
            row.is_recommended = False
    row.revision += 1
    commit(db, principal, request, row, "release."+payload.action)
    return release_view(row, True)


@router.get("/releases/{release_id}/download")
def private_download(release_id: UUID, principal: AdminPrincipal = release_read, db: Session = Depends(get_db)):
    row = get_row(db, ApkRelease, release_id)
    if not row.is_verified or row.signature_status != "verified":
        raise HTTPException(404, "Verified APK unavailable.")
    return FileResponse(apk.verified_file(row), media_type="application/vnd.android.package-archive", filename=f"smartfood-{row.version_code}.apk")


def content_view(row):
    return dict(slug=row.slug, title=row.title, body=row.content_json.get("body", ""), kind=row.kind, locale=row.locale,
                status=row.status, revision=row.revision, published_version=row.published_version, published_at=row.published_at)


def add_revision(db, row):
    db.add(ContentRevision(slug=row.slug, version=row.revision, title=row.title, body=row.content_json["body"]))


@router.get("/content")
def content_list(q: str = Query("", max_length=100), kind: ContentKind | None = None, status: str | None = Query(None, pattern="^(draft|published)$"),
                 limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
                 principal: AdminPrincipal = content_read, db: Session = Depends(get_db)):
    query = select(WebsiteContent)
    if q:
        query = query.where(or_(WebsiteContent.title.icontains(q, autoescape=True), WebsiteContent.slug.icontains(q, autoescape=True)))
    if kind:
        query = query.where(WebsiteContent.kind == kind)
    if status:
        query = query.where(WebsiteContent.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    return dict(total=total, items=[content_view(r) for r in db.scalars(query.order_by(WebsiteContent.slug).offset(offset).limit(limit))])


@router.post("/content", status_code=201, dependencies=csrf)
def create_content(payload: ContentInput, request: Request, principal: AdminPrincipal = content_write, db: Session = Depends(get_db)):
    if db.get(WebsiteContent, payload.slug):
        raise HTTPException(409, "Content slug already exists.")
    row = WebsiteContent(slug=payload.slug, title=payload.title, kind=payload.kind, locale=payload.locale,
                         revision=1, content_json={"body": payload.body}, updated_by_admin_id=principal.user.id)
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Content slug already exists.") from None
    add_revision(db, row)
    commit(db, principal, request, row, "content.create")
    return content_view(row)


@router.get("/content/{slug}")
def content_detail(slug: str, principal: AdminPrincipal = content_read, db: Session = Depends(get_db)):
    row = get_row(db, WebsiteContent, slug)
    versions = db.scalars(select(ContentRevision).where(ContentRevision.slug == slug).order_by(ContentRevision.version.desc()).limit(200))
    return dict(**content_view(row), versions=[dict(version=v.version, title=v.title, body=v.body, created_at=v.created_at) for v in versions],
                history=history(db, "website_content", slug))


@router.patch("/content/{slug}", dependencies=csrf)
def edit_content(slug: str, payload: ContentEdit, request: Request, principal: AdminPrincipal = content_write, db: Session = Depends(get_db)):
    row = get_row(db, WebsiteContent, slug, True)
    check_revision(row, payload.expected_revision)
    row.title, row.content_json = payload.title, {"body": payload.body}
    row.status = "draft"
    row.revision += 1
    row.updated_by_admin_id = principal.user.id
    add_revision(db, row)
    commit(db, principal, request, row, "content.edit", {"version": row.revision})
    return content_view(row)


@router.post("/content/{slug}/actions", dependencies=csrf)
def content_action(slug: str, payload: ContentAction, request: Request,
                   principal: AdminPrincipal = Depends(require_permission("content:publish")), db: Session = Depends(get_db)):
    row = get_row(db, WebsiteContent, slug, True)
    check_revision(row, payload.expected_revision)
    if not payload.confirmation:
        raise HTTPException(422, "Explicit confirmation required.")
    if payload.action == "publish":
        if row.kind in {"privacy", "terms"} and not payload.review_reference:
            raise HTTPException(422, "Reviewed legal content requires an approval reference for this version.")
        if not db.scalar(select(ContentRevision).where(ContentRevision.slug == slug, ContentRevision.version == row.revision)):
            raise HTTPException(409, "Save a reviewed draft before publication.")
        row.published_version = row.revision
        row.published_at = utcnow()
        row.status = "published"
    elif payload.action == "unpublish":
        row.published_version, row.published_at, row.status = None, None, "draft"
    else:
        previous = db.scalar(select(ContentRevision).where(ContentRevision.slug == slug, ContentRevision.version == payload.version))
        if previous is None:
            raise HTTPException(404, "Revision unavailable.")
        row.title, row.content_json, row.status = previous.title, {"body": previous.body}, "draft"
    row.revision += 1
    row.updated_by_admin_id = principal.user.id
    add_revision(db, row)
    commit(db, principal, request, row, "content."+payload.action,
           {"version": row.revision, "source_version": payload.version, "review_reference": payload.review_reference})
    return content_view(row)


def public_content_rows(db, kind=None, locale="en", slug=None, limit=100, offset=0):
    query = select(WebsiteContent, ContentRevision).join(ContentRevision,
        (ContentRevision.slug == WebsiteContent.slug) & (ContentRevision.version == WebsiteContent.published_version))
    query = query.where(WebsiteContent.locale == locale)
    if kind:
        query = query.where(WebsiteContent.kind == kind)
    if slug:
        query = query.where(WebsiteContent.slug == slug)
    return [dict(slug=c.slug, kind=c.kind, locale=c.locale, title=v.title, body=v.body,
                 version=v.version, published_at=c.published_at, format="plain_text")
            for c, v in db.execute(query.order_by(WebsiteContent.slug).offset(offset).limit(limit))]


@public.get("/content")
def published_content(kind: ContentKind | None = None, locale: str = Query("en", pattern="^(en|kn|hi)$"),
                      limit: int = Query(100, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    return dict(items=public_content_rows(db, kind, locale, limit=limit, offset=offset))


@public.get("/faqs")
def published_faqs(locale: str = Query("en", pattern="^(en|kn|hi)$"),
                   limit: int = Query(100, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    return dict(items=public_content_rows(db, "faq", locale, limit=limit, offset=offset))


@public.get("/content/{slug}")
def published_page(slug: str, locale: str = Query("en", pattern="^(en|kn|hi)$"), db: Session = Depends(get_db)):
    rows = public_content_rows(db, locale=locale, slug=slug)
    if not rows:
        raise HTTPException(404, "Published content unavailable.")
    return rows[0]


@public.get("/releases")
def published_releases(limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    rows = db.scalars(select(ApkRelease).where(ApkRelease.status == "published").order_by(ApkRelease.version_code.desc()).offset(offset).limit(limit))
    return dict(items=[release_view(r) for r in rows if availability(r)])


@public.get("/releases/latest")
def latest_release(db: Session = Depends(get_db)):
    row = db.scalar(select(ApkRelease).where(ApkRelease.status == "published", ApkRelease.is_recommended.is_(True)))
    return dict(status="available", release=release_view(row)) if row and availability(row) else dict(status="unavailable", release=None)


@public.get("/releases/{release_id}/download")
def public_download(release_id: UUID, db: Session = Depends(get_db)):
    row = get_row(db, ApkRelease, release_id)
    if not availability(row):
        raise HTTPException(404, "Approved APK unavailable.")
    return FileResponse(apk.verified_file(row), media_type="application/vnd.android.package-archive", filename=f"smartfood-{row.version_code}.apk",
                        headers={"Cache-Control": "no-store"})
