"""Internal case review and privacy-limited report oversight."""
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path as PathParam, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.v1.admin import AdminPrincipal, _audit, _validate_csrf, require_permission
from app.api.v1.complaints import _UPLOAD_ROOT, complaint_pdf_response
from app.db.models import AuditLog, Complaint, ComplaintStatus as Status, Notification, SavedReport, User
from app.db.session import get_db
from app.services.report_pdf import generate_analysis_report_pdf
from app.services.support_analytics import support_metrics

router = APIRouter(prefix="/admin/support", tags=["administrator support"])
read_cases = Depends(require_permission("complaints:read"))
write_cases = Depends(require_permission("complaints:write"))
read_reports = Depends(require_permission("support_reports:read"))
read_metrics = Depends(require_permission("support_analytics:read"))


@router.get("/analytics")
def analytics(start: date | None = None, end: date | None = None,
              principal: AdminPrincipal = read_metrics, db: Session = Depends(get_db)):
    if start and end and start > end:
        raise HTTPException(422, "Start must precede end.")
    since = datetime.combine(start, time.min, timezone.utc) if start else None
    until = datetime.combine(end + timedelta(days=1), time.min, timezone.utc) if end and end < date.max else None
    return support_metrics(db, since, until)

NEXT = {
    Status.SUBMITTED: [Status.UNDER_REVIEW],
    Status.UNDER_REVIEW: [Status.ADDITIONAL_INFO_REQUIRED, Status.RESOLVED, Status.REJECTED],
    Status.ADDITIONAL_INFO_REQUIRED: [Status.UNDER_REVIEW],
    Status.RESOLVED: [], Status.REJECTED: [],
}


def case_query(principal):
    query = select(Complaint).where(Complaint.is_draft.is_(False))
    if principal.role == "complaint_reviewer":
        query = query.where(or_(Complaint.assigned_admin_id.is_(None), Complaint.assigned_admin_id == principal.user.id))
    return query


def lookup(db, query):
    row = db.scalar(query)
    if row is None:
        raise HTTPException(404, "Record unavailable.")
    return row


def brief(c):
    return dict(id=c.id, ticket=c.ticket_code, product=c.product_name, barcode=c.barcode,
                category=c.category, status=c.status.value, reviewer=c.assigned_admin_id, created=c.created_at)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def page(db, query, model, limit, offset, serialize):
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(model.created_at.desc(), model.id).offset(offset).limit(limit))
    return dict(total=total, items=[serialize(row) for row in rows])


def dates(query, column, start, end):
    if start and end and start > end:
        raise HTTPException(422, "Start must precede end.")
    if start:
        query = query.where(column >= datetime.combine(start, time.min, timezone.utc))
    if end and end < date.max:
        query = query.where(column < datetime.combine(end + timedelta(days=1), time.min, timezone.utc))
    return query


@router.get("/complaints")
def cases(q: str = Query("", max_length=150), status: Status | None = None, category: str | None = None,
          limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
          principal: AdminPrincipal = read_cases, db: Session = Depends(get_db)):
    query = case_query(principal)
    if q:
        query = query.where(or_(*(col.icontains(q, autoescape=True) for col in
                                  (Complaint.ticket_code, Complaint.product_name, Complaint.barcode))))
    if status:
        query = query.where(Complaint.status == status)
    if category:
        query = query.where(Complaint.category == category)
    return page(db, query, Complaint, limit, offset, brief)


def reviewers_query():
    return select(User).where(User.admin_role.in_(["super_admin", "complaint_reviewer"]),
                              User.is_active.is_(True), User.is_suspended.is_(False), User.deleted_at.is_(None))


@router.get("/reviewers")
def reviewers(principal: AdminPrincipal = read_cases, db: Session = Depends(get_db)):
    query = reviewers_query()
    if principal.role == "complaint_reviewer":
        query = query.where(User.id == principal.user.id)
    return [dict(id=u.id, name=u.name) for u in db.scalars(query.order_by(User.name))]


@router.get("/complaints/{case_id}")
def detail(case_id: UUID, principal: AdminPrincipal = read_cases, db: Session = Depends(get_db)):
    c = lookup(db, case_query(principal).where(Complaint.id == case_id))
    history = db.scalars(select(AuditLog).where(AuditLog.resource_type == "complaint",
                         AuditLog.resource_id == str(c.id)).order_by(AuditLog.created_at, AuditLog.id))
    reports = db.scalars(select(SavedReport).where(SavedReport.scan_id == c.scan_id,
                         SavedReport.user_id == c.user_id)) if c.scan_id else []
    return dict(**brief(c), description=c.description, brand=c.brand, manufacturer=c.manufacturer,
                customer="Customer …" + str(c.user_id)[-6:], updated=c.updated_at, resolution=c.resolution_note,
                next_statuses=NEXT[c.status], evidence_count=len(c.evidence_paths or []),
                reports=[report_meta(r) for r in reports],
                history=[dict(at=h.created_at, actor=h.actor_user_id, **h.metadata_json) for h in history])


@router.get("/complaints/{case_id}/pdf")
def case_pdf(case_id: UUID, principal: AdminPrincipal = read_cases, db: Session = Depends(get_db)):
    return complaint_pdf_response(lookup(db, case_query(principal).where(Complaint.id == case_id)))


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_updated: datetime
    status: Status | None = None
    reviewer: UUID | None = None
    note: str | None = Field(None, min_length=1, max_length=2000)
    response: str | None = Field(None, min_length=1, max_length=2000)


@router.patch("/complaints/{case_id}", dependencies=[Depends(_validate_csrf)])
def review(case_id: UUID, payload: Review, request: Request, principal: AdminPrincipal = write_cases,
           db: Session = Depends(get_db)):
    c = lookup(db, case_query(principal).where(Complaint.id == case_id).with_for_update())
    if _as_utc(payload.expected_updated) != _as_utc(c.updated_at):
        raise HTTPException(409, "Another review changed this complaint. Reload before saving.")
    changes = {}
    if "reviewer" in payload.model_fields_set and payload.reviewer != c.assigned_admin_id:
        if principal.role == "complaint_reviewer" and payload.reviewer != principal.user.id:
            raise HTTPException(403, "Reviewers can only assign themselves.")
        if payload.reviewer:
            lookup(db, reviewers_query().where(User.id == payload.reviewer))
        c.assigned_admin_id = payload.reviewer
        changes["reviewer"] = str(payload.reviewer) if payload.reviewer else None
    if principal.role == "complaint_reviewer" and c.assigned_admin_id != principal.user.id:
        raise HTTPException(409, "Claim this complaint before reviewing.")
    if payload.response and not payload.status:
        raise HTTPException(422, "Choose a status for the customer response.")
    if payload.status:
        if payload.status not in NEXT[c.status]:
            raise HTTPException(409, "This status transition is unavailable.")
        if payload.status != Status.UNDER_REVIEW and not payload.response:
            raise HTTPException(422, "A customer-facing response is required.")
        changes.update(previous=c.status.value, status=payload.status.value)
        c.status = payload.status
        if not NEXT[c.status]:
            c.resolution_note = payload.response
        if c.status == Status.RESOLVED:
            created = c.created_at if c.created_at.tzinfo else c.created_at.replace(tzinfo=timezone.utc)
            changes["resolution_hours"] = (datetime.now(timezone.utc) - created).total_seconds() / 3600
        changes["response"] = payload.response
        db.add(Notification(user_id=c.user_id, category="complaint", title=f"Complaint {c.status.value.lower()}",
                            body=f"{c.ticket_code}: {payload.response or c.status.value}"))
    if payload.note:
        changes["note"] = payload.note
    if not changes:
        raise HTTPException(422, "No review changes supplied.")
    c.updated_at = datetime.now(timezone.utc)
    _audit(db, actor=principal.user, actor_role=principal.role, action="complaint.review", resource_type="complaint",
           resource_id=str(c.id), outcome="success", request=request, metadata=changes, commit=False)
    db.commit()
    return brief(c)


@router.get("/complaints/{case_id}/evidence/{index}")
def evidence(case_id: UUID, index: int = PathParam(ge=0), principal: AdminPrincipal = read_cases,
             db: Session = Depends(get_db)):
    c = lookup(db, case_query(principal).where(Complaint.id == case_id))
    paths = c.evidence_paths or []
    if index >= len(paths):
        raise HTTPException(404, "Evidence unavailable.")
    name = Path(paths[index]).name
    directory = _UPLOAD_ROOT.resolve() / str(c.id)
    path = (directory / name).resolve()
    if (path.parent != directory or paths[index] != f"uploads/complaints/{c.id}/{name}"
            or path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"} or not path.is_file()):
        raise HTTPException(404, "Evidence unavailable.")
    return FileResponse(path, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


def report_meta(r):
    return dict(id=r.id, code=r.report_code, product=r.product_name, language=r.language, created=r.created_at)


def report_query(principal):
    query = select(SavedReport)
    if principal.role == "complaint_reviewer":
        visible = case_query(principal).where(Complaint.user_id == SavedReport.user_id, Complaint.scan_id == SavedReport.scan_id)
        query = query.where(visible.exists())
    return query


@router.get("/reports")
def reports(q: str = Query("", max_length=150), start: date | None = None, end: date | None = None,
            limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
            principal: AdminPrincipal = read_reports, db: Session = Depends(get_db)):
    query = dates(report_query(principal), SavedReport.created_at, start, end)
    if q:
        query = query.where(or_(SavedReport.product_name.icontains(q, autoescape=True),
                                SavedReport.report_code.icontains(q, autoescape=True)))
    return page(db, query, SavedReport, limit, offset, report_meta)


@router.get("/reports/{report_id}")
def preview(report_id: UUID, principal: AdminPrincipal = read_reports, db: Session = Depends(get_db)):
    r = lookup(db, report_query(principal).where(SavedReport.id == report_id))
    return dict(**report_meta(r), **product_facts(r))


def product_facts(report):
    raw = report.report_payload or {}
    nutrients = [{k: item.get(k) for k in ("name", "value", "unit", "status")}
                 for item in raw.get("nutrients") or [] if isinstance(item, dict)]
    return dict(nutrients=nutrients, ingredients_text=raw.get("ingredients_text"))


@router.get("/reports/{report_id}/pdf")
def pdf(report_id: UUID, principal: AdminPrincipal = read_reports, db: Session = Depends(get_db)):
    r = lookup(db, report_query(principal).where(SavedReport.id == report_id))
    data = generate_analysis_report_pdf(dict(product_name=r.product_name, language=r.language, **product_facts(r)),
                                        report_code=r.report_code, created_at=r.created_at)
    return Response(data, media_type="application/pdf", headers={"Cache-Control": "no-store",
                    "Content-Disposition": f'attachment; filename="{r.report_code}.pdf"'})


@router.get("/notifications")
def notices(limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0), is_read: bool | None = None,
            principal: AdminPrincipal = Depends(require_permission("notifications:oversight")), db: Session = Depends(get_db)):
    query = select(Notification)
    if is_read is not None:
        query = query.where(Notification.is_read == is_read)
    return page(db, query, Notification, limit, offset, lambda n: dict(id=n.id, category=n.category,
                is_read=n.is_read, created=n.created_at))
