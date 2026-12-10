"""Tests for Phase 5B.2 Grocery List Management API endpoints."""

import uuid

import pytest

from app.api.v1.auth import clear_auth_rate_limits
from app.db.models import Product


@pytest.fixture(autouse=True)
def _clear_rate_limits():
    clear_auth_rate_limits()
    yield
    clear_auth_rate_limits()


def _register_and_headers(client, email: str, phone: str, name: str = "Test User") -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "name": name,
            "phone": phone,
            "email": email,
            "password": "StrongPassword!1",
            "confirm_password": "StrongPassword!1",
        },
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _create_product(db_session, name: str = "Rolled Oats", quantity_text: str = "500 g") -> Product:
    product = Product(
        barcode="8901234567890",
        name=name,
        brand="SmartBrand",
        quantity_text=quantity_text,
        nutrition_basis="per_100g",
        source_primary="manual",
        verification_status="verified",
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    return product


def test_grocery_endpoints_require_authentication(client):
    fake_id = uuid.uuid4()
    assert client.post("/api/v1/grocery/lists", json={"name": "Weekly"}).status_code == 401
    assert client.get("/api/v1/grocery/lists").status_code == 401
    assert client.get(f"/api/v1/grocery/lists/{fake_id}").status_code == 401
    assert client.patch(f"/api/v1/grocery/lists/{fake_id}", json={"name": "New"}).status_code == 401
    assert client.delete(f"/api/v1/grocery/lists/{fake_id}").status_code == 401
    assert client.post(f"/api/v1/grocery/lists/{fake_id}/items", json={"custom_name": "Milk"}).status_code == 401
    assert client.patch(f"/api/v1/grocery/lists/{fake_id}/items/{fake_id}", json={"is_checked": True}).status_code == 401
    assert client.delete(f"/api/v1/grocery/lists/{fake_id}/items/{fake_id}").status_code == 401


def test_grocery_list_crud_pagination_and_ownership(client):
    u1 = _register_and_headers(client, "g1@example.com", "+91 98765 10001", "Grocery User 1")
    u2 = _register_and_headers(client, "g2@example.com", "+91 98765 10002", "Grocery User 2")

    # Create 3 lists for u1
    l1 = client.post("/api/v1/grocery/lists", headers=u1, json={"name": "Weekly Essentials"})
    l2 = client.post("/api/v1/grocery/lists", headers=u1, json={"name": "Weekend Snacks"})
    l3 = client.post("/api/v1/grocery/lists", headers=u1, json={"name": "Breakfast"})
    assert l1.status_code == 201
    assert l2.status_code == 201
    assert l3.status_code == 201

    list_id = l1.json()["id"]
    assert l1.json()["total_items"] == 0
    assert l1.json()["checked_items"] == 0
    assert l1.json()["available_price_subtotal"] is None

    # Blank name rejected
    assert client.post("/api/v1/grocery/lists", headers=u1, json={"name": "   "}).status_code == 422

    # Pagination
    page1 = client.get("/api/v1/grocery/lists?limit=2&offset=0", headers=u1)
    assert page1.status_code == 200
    assert page1.json()["total"] == 3
    assert len(page1.json()["items"]) == 2

    page2 = client.get("/api/v1/grocery/lists?limit=2&offset=2", headers=u1)
    assert page2.status_code == 200
    assert len(page2.json()["items"]) == 1

    # Cross-user isolation -> 404
    assert client.get(f"/api/v1/grocery/lists/{list_id}", headers=u2).status_code == 404
    assert client.patch(f"/api/v1/grocery/lists/{list_id}", headers=u2, json={"name": "Stolen"}).status_code == 404
    assert client.delete(f"/api/v1/grocery/lists/{list_id}", headers=u2).status_code == 404
    assert client.get("/api/v1/grocery/lists", headers=u2).json()["total"] == 0

    # Rename list
    renamed = client.patch(f"/api/v1/grocery/lists/{list_id}", headers=u1, json={"name": "Monthly Groceries"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Monthly Groceries"

    # Delete list -> 204, then 404
    assert client.delete(f"/api/v1/grocery/lists/{list_id}", headers=u1).status_code == 204
    assert client.get(f"/api/v1/grocery/lists/{list_id}", headers=u1).status_code == 404


def test_grocery_items_pricing_validation_and_checklist(client, db_session):
    u1 = _register_and_headers(client, "items1@example.com", "+91 98765 20001", "Items User 1")
    u2 = _register_and_headers(client, "items2@example.com", "+91 98765 20002", "Items User 2")
    product = _create_product(db_session, name="Organic Oats", quantity_text="500 g")

    list_resp = client.post("/api/v1/grocery/lists", headers=u1, json={"name": "Pantry"})
    assert list_resp.status_code == 201
    list_id = list_resp.json()["id"]

    # Validation checks: neither product_id nor custom_name, negative price, non-positive quantity_count, bad UUID
    assert client.post(f"/api/v1/grocery/lists/{list_id}/items", headers=u1, json={}).status_code == 422
    assert (
        client.post(
            f"/api/v1/grocery/lists/{list_id}/items",
            headers=u1,
            json={"custom_name": "Milk", "unit_price": -10},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/grocery/lists/{list_id}/items",
            headers=u1,
            json={"custom_name": "Milk", "quantity_count": 0},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/grocery/lists/{list_id}/items",
            headers=u1,
            json={"product_id": "not-a-uuid"},
        ).status_code
        == 422
    )
    # Nonexistent product_id -> 404
    assert (
        client.post(
            f"/api/v1/grocery/lists/{list_id}/items",
            headers=u1,
            json={"product_id": str(uuid.uuid4())},
        ).status_code
        == 404
    )

    # 1. Add existing product without price -> price_source="unavailable", unit_price=None
    add_prod = client.post(
        f"/api/v1/grocery/lists/{list_id}/items",
        headers=u1,
        json={"product_id": str(product.id), "quantity_count": 2},
    )
    assert add_prod.status_code == 201
    prod_item = add_prod.json()
    assert prod_item["custom_name"] == "Organic Oats"
    assert prod_item["quantity"] == "500 g"
    assert prod_item["unit_price"] is None
    assert prod_item["line_total"] is None
    assert prod_item["price_source"] == "unavailable"
    assert prod_item["currency"] == "INR"

    # 2. Add custom item with manual price -> price_source="manual", Decimal subtotal
    add_custom = client.post(
        f"/api/v1/grocery/lists/{list_id}/items",
        headers=u1,
        json={"custom_name": "Fresh Apples", "quantity": "1 kg", "quantity_count": 1.5, "unit_price": "120.50"},
    )
    assert add_custom.status_code == 201
    custom_item = add_custom.json()
    assert custom_item["price_source"] == "manual"
    assert custom_item["currency"] == "INR"
    assert custom_item["line_total"] == "180.75"

    # Mixed currency on priced item rejected -> 422
    mixed = client.post(
        f"/api/v1/grocery/lists/{list_id}/items",
        headers=u1,
        json={"custom_name": "Imported Cheese", "unit_price": "5.00", "currency": "USD"},
    )
    assert mixed.status_code == 422

    # 3. Update first item: add manual price + check it
    upd1 = client.patch(
        f"/api/v1/grocery/lists/{list_id}/items/{prod_item['id']}",
        headers=u1,
        json={"unit_price": "99.25", "is_checked": True, "quantity": "2 x 500 g"},
    )
    assert upd1.status_code == 200
    assert upd1.json()["price_source"] == "manual"
    assert upd1.json()["is_checked"] is True
    assert upd1.json()["line_total"] == "198.50"

    # Verify list summary totals: 2 items, 1 checked, subtotal = 180.75 + 198.50 = 379.25
    detail = client.get(f"/api/v1/grocery/lists/{list_id}", headers=u1)
    assert detail.status_code == 200
    d = detail.json()
    assert d["total_items"] == 2
    assert d["checked_items"] == 1
    assert d["priced_items_count"] == 2
    assert d["unpriced_items_count"] == 0
    assert d["currency"] == "INR"
    assert d["has_mixed_currencies"] is False
    assert d["available_price_subtotal"] == "379.25"

    # Clear price on custom item -> reverts to unavailable, subtotal = 198.50
    clear_price = client.patch(
        f"/api/v1/grocery/lists/{list_id}/items/{custom_item['id']}",
        headers=u1,
        json={"unit_price": None},
    )
    assert clear_price.status_code == 200
    assert clear_price.json()["unit_price"] is None
    assert clear_price.json()["price_source"] == "unavailable"

    detail2 = client.get(f"/api/v1/grocery/lists/{list_id}", headers=u1).json()
    assert detail2["priced_items_count"] == 1
    assert detail2["unpriced_items_count"] == 1
    assert detail2["available_price_subtotal"] == "198.50"

    # Cross-user item access -> 404
    assert (
        client.patch(
            f"/api/v1/grocery/lists/{list_id}/items/{prod_item['id']}",
            headers=u2,
            json={"is_checked": False},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/grocery/lists/{list_id}/items/{prod_item['id']}", headers=u2).status_code == 404

    # Remove item -> 204, second delete -> 404
    assert client.delete(f"/api/v1/grocery/lists/{list_id}/items/{custom_item['id']}", headers=u1).status_code == 204
    assert client.delete(f"/api/v1/grocery/lists/{list_id}/items/{custom_item['id']}", headers=u1).status_code == 404
