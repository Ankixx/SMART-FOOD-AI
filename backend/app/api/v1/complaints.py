"""Simple complaint reporting API endpoints reusing the Complaint model."""

from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.core.config import get_settings
from app.services.report_pdf import generate_complaint_pdf
from app.core.image_validation import read_limited_upload, validate_uploaded_image
from app.db.models import Complaint, ComplaintStatus, Notification, Product, Scan, User
from app.db.session import get_db
from app.schemas.complaints import ComplaintCreateRequest, ComplaintListOut, ComplaintOut

router = APIRouter(prefix="/complaints", tags=["complaints"])

_UPLOAD_ROOT = Path(__file__).resolve().parents[3] / "uploads" / "complaints"


def _to_complaint_out(complaint: Complaint) -> ComplaintOut:
    return ComplaintOut(
        id=complaint.id,
        ticket_code=complaint.ticket_code,
        product_id=complaint.product_id,
        scan_id=complaint.scan_id,
        product_name=complaint.product_name,
        brand=complaint.brand,
        barcode=complaint.barcode,
        manufacturer=complaint.manufacturer,
        batch_number=complaint.batch_number,
        mfg_date=complaint.mfg_date,
        expiry_date=complaint.expiry_date,
        category=complaint.category,
        description=complaint.description,
        identified_concerns=complaint.identified_concerns or [],
        evidence_paths=complaint.evidence_paths or [],
        is_draft=complaint.is_draft,
        submitted_to_authority=False,
        status=complaint.status.value if hasattr(complaint.status, "value") else str(complaint.status),
        created_at=complaint.created_at,
        updated_at=complaint.updated_at,
    )


def _get_owned_complaint(db: Session, complaint_id: uuid.UUID, user_id: uuid.UUID) -> Complaint:
    complaint = db.scalar(
        select(Complaint).where(
            Complaint.id == complaint_id,
            Complaint.user_id == user_id,
        )
    )
    if complaint is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found.")
    return complaint


@router.post(
    "",
    response_model=ComplaintOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create an internal SmartFood AI complaint record",
)
def create_complaint(
    payload: ComplaintCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ComplaintOut:
    product_name = payload.product_name
    brand = payload.brand
    barcode = payload.barcode

    if payload.product_id is not None:
        product = db.get(Product, payload.product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
        product_name = product_name or product.name
        brand = brand or product.brand
        barcode = barcode or product.barcode

    if payload.scan_id is not None:
        scan = db.scalar(
            select(Scan).where(Scan.id == payload.scan_id, Scan.user_id == current_user.id)
        )
        if scan is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found.")

    complaint = Complaint(
        ticket_code=f"SF-CMP-{uuid.uuid4().hex[:8].upper()}",
        user_id=current_user.id,
        product_id=payload.product_id,
        scan_id=payload.scan_id,
        product_name=product_name,
        brand=brand,
        barcode=barcode,
        manufacturer=payload.manufacturer,
        batch_number=payload.batch_number,
        mfg_date=payload.mfg_date,
        expiry_date=payload.expiry_date,
        category=payload.category,
        description=payload.description,
        identified_concerns=payload.identified_concerns,
        evidence_paths=[],
        is_draft=payload.is_draft,
        submitted_to_authority=False,
        status=ComplaintStatus.SUBMITTED,
    )
    db.add(complaint)
    if not complaint.is_draft:
        db.add(Notification(user_id=current_user.id, title="Complaint received", category="complaint",
                            body=f"{complaint.ticket_code} was submitted for internal review."))
    db.commit()
    db.refresh(complaint)
    return _to_complaint_out(complaint)


@router.get(
    "",
    response_model=ComplaintListOut,
    summary="List complaints owned by the authenticated user",
)
def list_complaints(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ComplaintListOut:
    total = (
        db.scalar(
            select(func.count())
            .select_from(Complaint)
            .where(Complaint.user_id == current_user.id)
        )
        or 0
    )
    rows = db.scalars(
        select(Complaint)
        .where(Complaint.user_id == current_user.id)
        .order_by(Complaint.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return ComplaintListOut(
        items=[_to_complaint_out(c) for c in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{complaint_id}",
    response_model=ComplaintOut,
    summary="Retrieve a specific owned complaint",
)
def get_complaint(
    complaint_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ComplaintOut:
    return _to_complaint_out(_get_owned_complaint(db, complaint_id, current_user.id))


@router.post(
    "/{complaint_id}/evidence",
    response_model=ComplaintOut,
    summary="Upload an evidence image (JPEG/PNG/WEBP) for an owned complaint",
)
async def upload_complaint_evidence(
    complaint_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ComplaintOut:
    complaint = _get_owned_complaint(db, complaint_id, current_user.id)
    settings = get_settings()
    raw_bytes = await read_limited_upload(file)
    _, ext = validate_uploaded_image(
        raw_bytes,
        file.content_type,
        max_upload_size_mb=settings.max_upload_size_mb,
        empty_detail="Uploaded evidence file is empty.",
        too_large_detail=f"Evidence image exceeds max allowed size of {settings.max_upload_size_mb} MB.",
    )

    target_dir = _UPLOAD_ROOT / str(complaint.id)
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    (target_dir / filename).write_bytes(raw_bytes)

    rel_path = f"uploads/complaints/{complaint.id}/{filename}"
    updated_paths = list(complaint.evidence_paths or [])
    updated_paths.append(rel_path)
    complaint.evidence_paths = updated_paths
    db.commit()
    db.refresh(complaint)
    return _to_complaint_out(complaint)


def complaint_pdf_response(complaint: Complaint) -> Response:
    return Response(generate_complaint_pdf(complaint), media_type="application/pdf",
                    headers={"Cache-Control": "no-store",
                             "Content-Disposition": f'attachment; filename="{complaint.ticket_code}.pdf"'})


@router.get("/{complaint_id}/pdf")
def customer_pdf(complaint_id: uuid.UUID, current_user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> Response:
    return complaint_pdf_response(_get_owned_complaint(db, complaint_id, current_user.id))


@router.delete(
    "/{complaint_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an owned complaint record",
)
def delete_complaint(
    complaint_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    complaint = _get_owned_complaint(db, complaint_id, current_user.id)
    if not complaint.is_draft:
        raise HTTPException(409, "Submitted complaints are retained for review.")
    db.delete(complaint)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
