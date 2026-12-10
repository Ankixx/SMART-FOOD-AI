"""Saved Products API endpoints for Phase 5B.1."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.db.models import Product, SavedProduct, User
from app.db.session import get_db
from app.schemas.saved_products import (
    SavedProductCreateRequest,
    SavedProductListOut,
    SavedProductMetadataOut,
    SavedProductOut,
    SavedProductUpdateRequest,
)

router = APIRouter(prefix="/saved-products", tags=["saved-products"])


def _to_saved_product_out(saved: SavedProduct, product: Product) -> SavedProductOut:
    return SavedProductOut(
        id=saved.id,
        product_id=saved.product_id,
        notes=saved.notes,
        created_at=saved.created_at,
        product=SavedProductMetadataOut.model_validate(product),
    )


def _get_owned_saved_product(
    db: Session,
    saved_id: uuid.UUID,
    user_id: uuid.UUID,
) -> tuple[SavedProduct, Product]:
    row = db.execute(
        select(SavedProduct, Product)
        .join(Product, Product.id == SavedProduct.product_id)
        .where(
            SavedProduct.id == saved_id,
            SavedProduct.user_id == user_id,
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved product not found.")
    return row[0], row[1]


@router.post(
    "",
    response_model=SavedProductOut,
    status_code=status.HTTP_201_CREATED,
    summary="Save a product to the current user's saved list",
)
def save_product(
    payload: SavedProductCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SavedProductOut:
    product = db.get(Product, payload.product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    existing = db.scalar(
        select(SavedProduct.id).where(
            SavedProduct.user_id == current_user.id,
            SavedProduct.product_id == product.id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Product is already saved.")

    saved = SavedProduct(
        user_id=current_user.id,
        product_id=product.id,
        notes=payload.notes,
    )
    db.add(saved)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Product is already saved.") from None

    db.refresh(saved)
    return _to_saved_product_out(saved, product)


@router.get(
    "",
    response_model=SavedProductListOut,
    summary="List the current user's saved products with pagination",
)
def list_saved_products(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SavedProductListOut:
    total = (
        db.scalar(
            select(func.count())
            .select_from(SavedProduct)
            .where(SavedProduct.user_id == current_user.id)
        )
        or 0
    )

    rows = db.execute(
        select(SavedProduct, Product)
        .join(Product, Product.id == SavedProduct.product_id)
        .where(SavedProduct.user_id == current_user.id)
        .order_by(SavedProduct.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    items = [_to_saved_product_out(saved, product) for saved, product in rows]
    return SavedProductListOut(items=items, total=total, limit=limit, offset=offset)


@router.patch(
    "/{saved_id}",
    response_model=SavedProductOut,
    summary="Update personal notes on a saved product",
)
def update_saved_product(
    saved_id: uuid.UUID,
    payload: SavedProductUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SavedProductOut:
    saved, product = _get_owned_saved_product(db, saved_id, current_user.id)
    if "notes" in payload.model_fields_set:
        saved.notes = payload.notes
        db.commit()
        db.refresh(saved)
    return _to_saved_product_out(saved, product)


@router.delete(
    "/{saved_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a product from the current user's saved list",
)
def delete_saved_product(
    saved_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    saved, _ = _get_owned_saved_product(db, saved_id, current_user.id)
    db.delete(saved)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
