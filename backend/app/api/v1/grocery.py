"""Grocery List Management API endpoints for Phase 5B.2."""

from decimal import Decimal, ROUND_HALF_UP
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.v1.deps import get_current_user
from app.db.models import GroceryList, GroceryListItem, Product, User
from app.db.session import get_db
from app.schemas.grocery import (
    GroceryItemCreateRequest,
    GroceryItemOut,
    GroceryItemUpdateRequest,
    GroceryListCreateRequest,
    GroceryListDetailOut,
    GroceryListPaginatedOut,
    GroceryListSummaryOut,
    GroceryListUpdateRequest,
)

router = APIRouter(prefix="/grocery", tags=["grocery-lists"])

_CENT = Decimal("0.01")


def _to_decimal_price(value: float | Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


def _compute_line_total(unit_price: Decimal | None, quantity_count: float) -> Decimal | None:
    if unit_price is None:
        return None
    return (unit_price * Decimal(str(quantity_count))).quantize(_CENT, rounding=ROUND_HALF_UP)


def _to_item_out(item: GroceryListItem) -> GroceryItemOut:
    unit_price = _to_decimal_price(item.unit_price)
    return GroceryItemOut(
        id=item.id,
        grocery_list_id=item.grocery_list_id,
        product_id=item.product_id,
        custom_name=item.custom_name,
        quantity=item.quantity,
        quantity_count=item.quantity_count,
        unit_price=unit_price,
        line_total=_compute_line_total(unit_price, item.quantity_count),
        currency=item.currency,
        price_source=item.price_source,
        is_checked=item.is_checked,
        last_verdict=item.last_verdict,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _summarize_list(grocery_list: GroceryList) -> dict:
    items = grocery_list.items
    total_items = len(items)
    checked_items = sum(1 for item in items if item.is_checked)
    priced_items = [item for item in items if item.unit_price is not None]
    priced_items_count = len(priced_items)
    unpriced_items_count = total_items - priced_items_count

    priced_currencies = {item.currency for item in priced_items}
    has_mixed_currencies = len(priced_currencies) > 1

    if has_mixed_currencies:
        currency: str | None = None
        subtotal: Decimal | None = None
    elif priced_items_count == 0:
        all_currencies = {item.currency for item in items}
        currency = next(iter(all_currencies)) if len(all_currencies) == 1 else "INR"
        subtotal = None
    else:
        currency = next(iter(priced_currencies))
        total_dec = Decimal("0.00")
        for item in priced_items:
            line = _compute_line_total(_to_decimal_price(item.unit_price), item.quantity_count)
            if line is not None:
                total_dec += line
        subtotal = total_dec.quantize(_CENT, rounding=ROUND_HALF_UP)

    return {
        "id": grocery_list.id,
        "name": grocery_list.name,
        "total_items": total_items,
        "checked_items": checked_items,
        "priced_items_count": priced_items_count,
        "unpriced_items_count": unpriced_items_count,
        "currency": currency,
        "has_mixed_currencies": has_mixed_currencies,
        "available_price_subtotal": subtotal,
        "created_at": grocery_list.created_at,
        "updated_at": grocery_list.updated_at,
    }


def _to_list_summary_out(grocery_list: GroceryList) -> GroceryListSummaryOut:
    return GroceryListSummaryOut(**_summarize_list(grocery_list))


def _to_list_detail_out(grocery_list: GroceryList) -> GroceryListDetailOut:
    summary = _summarize_list(grocery_list)
    ordered_items = sorted(grocery_list.items, key=lambda i: i.created_at)
    return GroceryListDetailOut(
        **summary,
        items=[_to_item_out(item) for item in ordered_items],
    )


def _get_owned_list(db: Session, list_id: uuid.UUID, user_id: uuid.UUID, *, load_items: bool = False) -> GroceryList:
    stmt = select(GroceryList).where(
        GroceryList.id == list_id,
        GroceryList.user_id == user_id,
    )
    if load_items:
        stmt = stmt.options(selectinload(GroceryList.items))
    grocery_list = db.scalar(stmt)
    if grocery_list is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grocery list not found.")
    return grocery_list


def _get_owned_item(
    db: Session,
    list_id: uuid.UUID,
    item_id: uuid.UUID,
    user_id: uuid.UUID,
) -> GroceryListItem:
    item = db.scalar(
        select(GroceryListItem)
        .join(GroceryList, GroceryList.id == GroceryListItem.grocery_list_id)
        .where(
            GroceryListItem.id == item_id,
            GroceryListItem.grocery_list_id == list_id,
            GroceryList.user_id == user_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grocery list item not found.")
    return item


def _ensure_single_priced_currency(
    db: Session,
    list_id: uuid.UUID,
    target_currency: str,
    *,
    exclude_item_id: uuid.UUID | None = None,
) -> None:
    stmt = select(GroceryListItem.currency).where(
        GroceryListItem.grocery_list_id == list_id,
        GroceryListItem.unit_price.is_not(None),
    )
    if exclude_item_id is not None:
        stmt = stmt.where(GroceryListItem.id != exclude_item_id)
    existing_currencies = {row for row in db.scalars(stmt).all()}
    if existing_currencies and target_currency not in existing_currencies:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Mixed currencies are not allowed in the same grocery list "
                f"(existing: {', '.join(sorted(existing_currencies))}, got: {target_currency})."
            ),
        )


@router.post(
    "/lists",
    response_model=GroceryListDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new grocery list",
)
def create_grocery_list(
    payload: GroceryListCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroceryListDetailOut:
    grocery_list = GroceryList(user_id=current_user.id, name=payload.name)
    db.add(grocery_list)
    db.commit()
    db.refresh(grocery_list)
    return _to_list_detail_out(_get_owned_list(db, grocery_list.id, current_user.id, load_items=True))


@router.get(
    "/lists",
    response_model=GroceryListPaginatedOut,
    summary="List all grocery lists owned by the authenticated user",
)
def list_grocery_lists(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroceryListPaginatedOut:
    total = (
        db.scalar(
            select(func.count())
            .select_from(GroceryList)
            .where(GroceryList.user_id == current_user.id)
        )
        or 0
    )
    lists = db.scalars(
        select(GroceryList)
        .options(selectinload(GroceryList.items))
        .where(GroceryList.user_id == current_user.id)
        .order_by(GroceryList.updated_at.desc(), GroceryList.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return GroceryListPaginatedOut(
        items=[_to_list_summary_out(gl) for gl in lists],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/lists/{list_id}",
    response_model=GroceryListDetailOut,
    summary="Retrieve an individual grocery list with its items and subtotal",
)
def get_grocery_list(
    list_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroceryListDetailOut:
    grocery_list = _get_owned_list(db, list_id, current_user.id, load_items=True)
    return _to_list_detail_out(grocery_list)


@router.patch(
    "/lists/{list_id}",
    response_model=GroceryListDetailOut,
    summary="Rename an owned grocery list",
)
def rename_grocery_list(
    list_id: uuid.UUID,
    payload: GroceryListUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroceryListDetailOut:
    grocery_list = _get_owned_list(db, list_id, current_user.id, load_items=True)
    grocery_list.name = payload.name
    db.commit()
    db.refresh(grocery_list)
    return _to_list_detail_out(grocery_list)


@router.delete(
    "/lists/{list_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an owned grocery list",
)
def delete_grocery_list(
    list_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    grocery_list = _get_owned_list(db, list_id, current_user.id)
    db.delete(grocery_list)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/lists/{list_id}/items",
    response_model=GroceryItemOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add an existing product or custom item to a grocery list",
)
def add_grocery_item(
    list_id: uuid.UUID,
    payload: GroceryItemCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroceryItemOut:
    grocery_list = _get_owned_list(db, list_id, current_user.id)

    resolved_name = payload.custom_name
    resolved_quantity = payload.quantity
    if payload.product_id is not None:
        product = db.get(Product, payload.product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
        if not resolved_name:
            resolved_name = product.name[:180]
        if resolved_quantity is None and product.quantity_text:
            resolved_quantity = product.quantity_text[:64]

    if payload.unit_price is not None:
        _ensure_single_priced_currency(db, grocery_list.id, payload.currency)
        price_source = "manual"
    else:
        price_source = "unavailable"

    item = GroceryListItem(
        grocery_list_id=grocery_list.id,
        product_id=payload.product_id,
        custom_name=resolved_name,
        quantity=resolved_quantity,
        quantity_count=payload.quantity_count,
        unit_price=payload.unit_price,
        currency=payload.currency,
        price_source=price_source,
        is_checked=payload.is_checked,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _to_item_out(item)


@router.patch(
    "/lists/{list_id}/items/{item_id}",
    response_model=GroceryItemOut,
    summary="Update a grocery item (name, quantity, manual price, or checked status)",
)
def update_grocery_item(
    list_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: GroceryItemUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroceryItemOut:
    item = _get_owned_item(db, list_id, item_id, current_user.id)
    fields = payload.model_fields_set

    if "custom_name" in fields and payload.custom_name is not None:
        item.custom_name = payload.custom_name
    if "quantity" in fields:
        item.quantity = payload.quantity
    if "quantity_count" in fields and payload.quantity_count is not None:
        item.quantity_count = payload.quantity_count
    if "is_checked" in fields and payload.is_checked is not None:
        item.is_checked = payload.is_checked

    next_currency = payload.currency if ("currency" in fields and payload.currency is not None) else item.currency
    if "unit_price" in fields:
        if payload.unit_price is None:
            item.unit_price = None
            item.price_source = "unavailable"
        else:
            _ensure_single_priced_currency(db, list_id, next_currency, exclude_item_id=item.id)
            item.unit_price = payload.unit_price
            item.price_source = "manual"
    elif "currency" in fields and payload.currency is not None and item.unit_price is not None:
        _ensure_single_priced_currency(db, list_id, next_currency, exclude_item_id=item.id)

    if "currency" in fields and payload.currency is not None:
        item.currency = payload.currency

    db.commit()
    db.refresh(item)
    return _to_item_out(item)


@router.delete(
    "/lists/{list_id}/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove an item from a grocery list",
)
def delete_grocery_item(
    list_id: uuid.UUID,
    item_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    item = _get_owned_item(db, list_id, item_id, current_user.id)
    db.delete(item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
