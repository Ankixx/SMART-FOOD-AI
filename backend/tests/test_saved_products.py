"""Tests for Phase 5B.1 Saved Products API endpoints."""

from datetime import datetime, timedelta, timezone
import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.api.v1.auth import clear_auth_rate_limits
from app.db.models import Product, SavedProduct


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
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create_product(db_session, name: str = "Oats Biscuits", barcode: str = "8901234567890") -> Product:
    product = Product(
        barcode=barcode,
        name=name,
        brand="NutriChoice",
        variant="Classic",
        category="Snacks",
        quantity_text="150 g",
        nutrition_basis="per_100g",
        serving_size_g=30.0,
        source_primary="manual",
        verification_status="verified",
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    return product


def test_saved_products_require_authentication(client):
    fake_id = uuid.uuid4()
    assert client.post("/api/v1/saved-products", json={"product_id": str(fake_id)}).status_code == 401
    assert client.get("/api/v1/saved-products").status_code == 401
    assert client.patch(f"/api/v1/saved-products/{fake_id}", json={"notes": "hi"}).status_code == 401
    assert client.delete(f"/api/v1/saved-products/{fake_id}").status_code == 401


def test_save_list_update_delete_and_ownership_enforcement(client, db_session):
    user1_headers = _register_and_headers(client, "u1@example.com", "+91 98765 00001", "User One")
    user2_headers = _register_and_headers(client, "u2@example.com", "+91 98765 00002", "User Two")

    p1 = _create_product(db_session, name="Whole Oats", barcode="8901111111111")
    p2 = _create_product(db_session, name="Almond Milk", barcode="8902222222222")
    p3 = _create_product(db_session, name="Greek Yogurt", barcode="8903333333333")

    # Nonexistent product -> 404
    missing_resp = client.post(
        "/api/v1/saved-products",
        headers=user1_headers,
        json={"product_id": str(uuid.uuid4()), "notes": "Test"},
    )
    assert missing_resp.status_code == 404

    # Notes > 2000 chars -> 422
    too_long_resp = client.post(
        "/api/v1/saved-products",
        headers=user1_headers,
        json={"product_id": str(p1.id), "notes": "x" * 2001},
    )
    assert too_long_resp.status_code == 422

    # Save p1 -> 201 with product metadata
    save1 = client.post(
        "/api/v1/saved-products",
        headers=user1_headers,
        json={"product_id": str(p1.id), "notes": "Low sugar breakfast option"},
    )
    assert save1.status_code == 201, save1.text
    s1_data = save1.json()
    assert s1_data["product_id"] == str(p1.id)
    assert s1_data["notes"] == "Low sugar breakfast option"
    assert s1_data["product"]["name"] == "Whole Oats"
    assert s1_data["product"]["brand"] == "NutriChoice"
    assert s1_data["product"]["barcode"] == "8901111111111"

    # Duplicate save -> 409
    dup_resp = client.post(
        "/api/v1/saved-products",
        headers=user1_headers,
        json={"product_id": str(p1.id), "notes": "Again"},
    )
    assert dup_resp.status_code == 409

    # Save p2 and p3 for pagination test
    save2 = client.post("/api/v1/saved-products", headers=user1_headers, json={"product_id": str(p2.id)})
    save3 = client.post("/api/v1/saved-products", headers=user1_headers, json={"product_id": str(p3.id)})
    assert save2.status_code == 201
    assert save3.status_code == 201

    # Ensure deterministic created_at ordering for pagination assertions
    base_time = datetime.now(timezone.utc)
    for idx, sid in enumerate([s1_data["id"], save2.json()["id"], save3.json()["id"]]):
        row = db_session.get(SavedProduct, uuid.UUID(sid))
        row.created_at = base_time + timedelta(seconds=idx)
    db_session.commit()

    # Pagination: limit=2, offset=0 -> newest first (p3, p2), total=3
    page1 = client.get("/api/v1/saved-products?limit=2&offset=0", headers=user1_headers)
    assert page1.status_code == 200
    p1_json = page1.json()
    assert p1_json["total"] == 3
    assert p1_json["limit"] == 2
    assert p1_json["offset"] == 0
    assert [item["product_id"] for item in p1_json["items"]] == [str(p3.id), str(p2.id)]

    # Pagination: limit=2, offset=2 -> p1
    page2 = client.get("/api/v1/saved-products?limit=2&offset=2", headers=user1_headers)
    assert page2.status_code == 200
    assert [item["product_id"] for item in page2.json()["items"]] == [str(p1.id)]

    # User 2 sees empty list
    u2_list = client.get("/api/v1/saved-products", headers=user2_headers)
    assert u2_list.status_code == 200
    assert u2_list.json()["total"] == 0
    assert u2_list.json()["items"] == []

    # User 2 cannot PATCH or DELETE User 1's saved product -> 404
    saved_id = s1_data["id"]
    assert (
        client.patch(f"/api/v1/saved-products/{saved_id}", headers=user2_headers, json={"notes": "hijack"}).status_code
        == 404
    )
    assert client.delete(f"/api/v1/saved-products/{saved_id}", headers=user2_headers).status_code == 404

    # User 1 PATCH > 2000 chars -> 422
    assert (
        client.patch(
            f"/api/v1/saved-products/{saved_id}", headers=user1_headers, json={"notes": "a" * 2001}
        ).status_code
        == 422
    )

    # User 1 PATCH valid notes -> 200
    patch_resp = client.patch(
        f"/api/v1/saved-products/{saved_id}",
        headers=user1_headers,
        json={"notes": "Updated note"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["notes"] == "Updated note"

    # Nonexistent saved_id PATCH & DELETE -> 404
    missing_saved_id = uuid.uuid4()
    assert (
        client.patch(
            f"/api/v1/saved-products/{missing_saved_id}", headers=user1_headers, json={"notes": "none"}
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/saved-products/{missing_saved_id}", headers=user1_headers).status_code == 404

    # User 1 DELETE -> 204, second DELETE -> 404
    del_resp = client.delete(f"/api/v1/saved-products/{saved_id}", headers=user1_headers)
    assert del_resp.status_code == 204
    assert del_resp.content == b""
    assert client.delete(f"/api/v1/saved-products/{saved_id}", headers=user1_headers).status_code == 404


def test_concurrent_duplicate_save_returns_409(client, db_session, monkeypatch):
    headers = _register_and_headers(client, "race@example.com", "+91 98765 00003", "Race User")
    product = _create_product(db_session, name="Muesli", barcode="8904444444444")

    original_commit = db_session.commit
    call_count = {"n": 0}

    def simulated_race_commit():
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise IntegrityError("INSERT INTO saved_products ...", {}, Exception("UNIQUE constraint failed"))
        return original_commit()

    monkeypatch.setattr(db_session, "commit", simulated_race_commit)

    resp = client.post(
        "/api/v1/saved-products",
        headers=headers,
        json={"product_id": str(product.id), "notes": "Concurrent request"},
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Product is already saved."
