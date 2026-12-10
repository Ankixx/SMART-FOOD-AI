"""Phase 6A administrator authentication, RBAC, analytics, and audit tests."""

from datetime import timedelta

from sqlalchemy import select

from app.api.v1.admin import clear_admin_rate_limits
from app.core.security import create_access_token, hash_password
from app.db.base import utcnow
from app.db.models import (
    AdminRole,
    ApiUsageLog,
    AuditLog,
    Complaint,
    ComplaintStatus,
    HealthProfile,
    Product,
    Recommendation,
    RecommendationVerdict,
    SavedReport,
    Scan,
    User,
    UserRole,
    UserSession,
    AdditiveReference,
    AllergenReference,
    IngredientReference,
    NutritionCorrection,
    ProductNutritionFact,
)


def _create_admin(db_session, role: str = AdminRole.SUPER_ADMIN.value, email: str = "root@example.com", active: bool = True) -> User:
    user = User(
        role=UserRole.SUPER_ADMIN if role == AdminRole.SUPER_ADMIN.value else UserRole.ADMIN,
        admin_role=role,
        name="Panel Admin",
        email=email,
        phone=f"+1555000{len(email):04d}",
        password_hash=hash_password("SecureAdminPass!2026"),
        is_active=active,
    )
    db_session.add(user)
    db_session.commit()
    return user


def _login(client, email: str = "root@example.com"):
    return client.post(
        "/api/v1/admin/auth/login",
        json={"email": email, "password": "SecureAdminPass!2026", "device_info": "pytest browser"},
    )


def _bearer(response) -> dict[str, str]:
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_admin_login_uses_argon2_cookie_rotation_logout_and_audit(client, db_session):
    clear_admin_rate_limits()
    admin = _create_admin(db_session)

    login = _login(client)
    assert login.status_code == 200
    assert login.json()["administrator"]["role"] == "super_admin"
    assert "refresh_token" not in login.json()
    assert "password_hash" not in login.json()
    assert client.cookies.get("smartfood_admin_refresh")
    csrf = client.cookies.get("smartfood_admin_csrf")
    assert csrf
    cookies = {cookie.name: cookie for cookie in client.cookies.jar}
    refresh_cookie = cookies["smartfood_admin_refresh"]
    assert refresh_cookie.path == "/api/v1/admin/auth"
    assert refresh_cookie.has_nonstandard_attr("HttpOnly")
    assert cookies["smartfood_admin_csrf"].path == "/"
    assert not cookies["smartfood_admin_csrf"].has_nonstandard_attr("HttpOnly")
    headers = _bearer(login)

    me = client.get("/api/v1/admin/auth/me", headers=headers)
    assert me.status_code == 200
    assert "administrators:write" in me.json()["permissions"]
    assert client.get("/api/v1/customer/health-profile", headers=headers).status_code == 403
    sessions = client.get("/api/v1/admin/auth/sessions", headers=headers)
    assert sessions.status_code == 200
    assert sessions.json()["items"][0]["current"] is True

    old_refresh = client.cookies.get("smartfood_admin_refresh")
    renew = client.post("/api/v1/admin/auth/renew", headers={"X-CSRF-Token": csrf})
    assert renew.status_code == 200
    assert client.cookies.get("smartfood_admin_refresh") != old_refresh
    assert client.post("/api/v1/admin/auth/renew", headers={"X-CSRF-Token": csrf}).status_code == 200

    csrf = client.cookies.get("smartfood_admin_csrf")
    logout = client.post("/api/v1/admin/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout.status_code == 200
    assert not client.cookies
    assert client.post("/api/v1/admin/auth/renew", headers={"X-CSRF-Token": csrf}).status_code == 401
    assert client.get("/api/v1/admin/auth/me", headers=headers).status_code == 401

    actions = db_session.scalars(select(AuditLog.action).where(AuditLog.actor_user_id == admin.id)).all()
    assert "admin.login.succeeded" in actions
    assert "admin.session.renewed" in actions
    assert "admin.logout" in actions


def test_invalid_login_lockout_customer_separation_and_disabled_admin_denial(client, db_session):
    clear_admin_rate_limits()
    admin = _create_admin(db_session)
    customer = User(
        role=UserRole.CUSTOMER,
        name="Customer",
        email="customer@example.com",
        phone="+15551234567",
        password_hash=hash_password("CustomerPass!2026"),
    )
    disabled = User(
        role=UserRole.ADMIN,
        admin_role=AdminRole.ANALYST.value,
        name="Disabled Analyst",
        email="disabled@example.com",
        phone="+15551234568",
        password_hash=hash_password("SecureAdminPass!2026"),
        is_active=False,
    )
    db_session.add_all([customer, disabled])
    db_session.commit()

    bad = client.post("/api/v1/admin/auth/login", json={"email": admin.email, "password": "wrong"})
    assert bad.status_code == 401
    db_session.refresh(admin)
    assert admin.failed_login_attempts == 1

    customer_login = client.post(
        "/api/v1/admin/auth/login",
        json={"email": customer.email, "password": "CustomerPass!2026"},
    )
    assert customer_login.status_code == 401
    disabled_login = _login(client, disabled.email)
    assert disabled_login.status_code == 403

    for _ in range(4):
        client.post("/api/v1/admin/auth/login", json={"email": admin.email, "password": "wrong"})
    db_session.refresh(admin)
    assert admin.locked_until is not None
    locked = _login(client)
    assert locked.status_code == 423
    assert db_session.scalar(select(AuditLog.id).where(AuditLog.action == "admin.login.failed")) is not None


def test_customer_access_token_and_lower_roles_are_denied_admin_only_routes(client, db_session):
    clear_admin_rate_limits()
    customer = User(
        role=UserRole.CUSTOMER,
        name="Customer",
        email="customer2@example.com",
        phone="+15551234569",
        password_hash=hash_password("CustomerPass!2026"),
    )
    manager = _create_admin(db_session, AdminRole.PRODUCT_MANAGER.value, "manager@example.com")
    db_session.add(customer)
    db_session.commit()
    customer_token = create_access_token(str(customer.id), UserRole.CUSTOMER.value)
    assert client.get("/api/v1/admin/dashboard/metrics", headers={"Authorization": f"Bearer {customer_token}"}).status_code == 401

    manager_login = _login(client, manager.email)
    assert manager_login.status_code == 200
    manager_headers = _bearer(manager_login)
    assistant = "/api/v1/recommendations/assistant"
    question = {"question": "What information is available?"}
    assert client.post(assistant, json=question, headers=manager_headers).status_code in (401, 403)
    assert client.post(assistant, json=question, headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.get("/api/v1/admin/audit-logs", headers=manager_headers).status_code == 403
    assert client.get("/api/v1/admin/administrators", headers=manager_headers).status_code == 403
    assert client.get("/api/v1/admin/dashboard/metrics", headers=manager_headers).status_code == 200
    manager_dashboard = client.get("/api/v1/admin/dashboard/metrics", headers=manager_headers).json()
    assert manager_dashboard["recent_activities"] == []
    assert client.get("/api/v1/admin/dashboard/activity", headers=manager_headers).status_code == 403
    assert client.get("/api/v1/recommendations/rules", headers=manager_headers).status_code == 200
    assert client.get("/api/v1/customer/health-profile", headers=manager_headers).status_code == 403
    assert client.get("/api/v1/admin/auth/permissions", headers=manager_headers).json()["role"] == "product_manager"


def test_session_expiration_revocation_and_csrf_are_enforced(client, db_session):
    clear_admin_rate_limits()
    admin = _create_admin(db_session)
    login = _login(client)
    headers = _bearer(login)
    assert client.post("/api/v1/admin/auth/renew").status_code == 403
    session = db_session.scalar(select(UserSession).where(UserSession.user_id == admin.id))
    assert session is not None

    revoked = client.delete(f"/api/v1/admin/auth/sessions/{session.id}", headers=headers)
    assert revoked.status_code == 200
    assert client.get("/api/v1/admin/auth/me", headers=headers).status_code == 401

    another = _create_admin(db_session, AdminRole.ANALYST.value, "analyst@example.com")
    login2 = _login(client, another.email)
    session2 = db_session.scalar(select(UserSession).where(UserSession.user_id == another.id))
    assert session2 is not None
    session2.expires_at = utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert client.get("/api/v1/admin/auth/me", headers=_bearer(login2)).status_code == 401


def test_super_admin_management_prevents_self_lockout_and_last_super_admin_loss(client, db_session):
    clear_admin_rate_limits()
    super_admin = _create_admin(db_session)
    login = _login(client)
    headers = _bearer(login)

    self_change = client.patch(
        f"/api/v1/admin/administrators/{super_admin.id}",
        json={"role": "analyst"},
        headers=headers,
    )
    assert self_change.status_code == 409
    last_super = client.patch(
        f"/api/v1/admin/administrators/{super_admin.id}",
        json={"is_active": False},
        headers=headers,
    )
    assert last_super.status_code == 409

    target = _create_admin(db_session, AdminRole.ANALYST.value, "analyst2@example.com")
    update = client.patch(
        f"/api/v1/admin/administrators/{target.id}",
        json={"role": "complaint_reviewer", "is_active": False},
        headers=headers,
    )
    assert update.status_code == 200
    assert update.json()["role"] == "complaint_reviewer"
    assert update.json()["is_active"] is False
    assert db_session.scalar(select(AuditLog.id).where(AuditLog.action == "admin.account.updated")) is not None


def test_dashboard_uses_database_aggregates_and_excludes_health_profile_data(client, db_session):
    clear_admin_rate_limits()
    _create_admin(db_session)
    customer = User(
        role=UserRole.CUSTOMER,
        name="Private Customer",
        email="private@example.com",
        phone="+15550001111",
        password_hash=hash_password("CustomerPass!2026"),
    )
    db_session.add(customer)
    db_session.flush()
    product = Product(name="Verified product", category="snacks")
    db_session.add(product)
    db_session.flush()
    scan = Scan(user_id=customer.id, product_id=product.id, scan_type="personalized_evaluation", created_at=utcnow())
    db_session.add(scan)
    db_session.flush()
    db_session.add(
        Recommendation(
            scan_id=scan.id,
            verdict=RecommendationVerdict.BUY_WITH_CAUTION,
            explanation="test record",
            suggested_next_action="review label",
        )
    )
    db_session.add(
        Complaint(
            ticket_code="TEST-6A-1",
            user_id=customer.id,
            category="label concern",
            description="test complaint",
            status=ComplaintStatus.SUBMITTED,
            is_draft=False,
        )
    )
    db_session.add(SavedReport(report_code="RPT-6A-1", user_id=customer.id, product_name="Verified product"))
    db_session.add(ApiUsageLog(method="GET", path="/api/v1/products/barcode/8900000000012", status_code=200, duration_ms=11.0))
    db_session.add(ApiUsageLog(method="POST", path="/api/v1/analysis/label-image", status_code=200, duration_ms=19.0))
    db_session.add(
        HealthProfile(
            user_id=customer.id,
            allergies=["private allergy note"],
            conditions=["private condition note"],
        )
    )
    db_session.commit()

    login = _login(client)
    response = client.get("/api/v1/admin/dashboard/metrics", headers=_bearer(login))
    assert response.status_code == 200
    body = response.json()
    metrics = {metric["key"]: metric for metric in body["metrics"]}
    assert metrics["customers_total"]["value"] == 1
    assert metrics["customers_active_30d"]["value"] == 1
    assert metrics["products_total"]["value"] == 1
    assert metrics["analyses_total"]["value"] == 1
    assert metrics["barcode_lookups"]["value"] == 1
    assert metrics["ocr_activity"]["value"] == 1
    assert metrics["recommendations_total"]["value"] == 1
    assert metrics["complaints_pending"]["value"] == 1
    assert metrics["reports_available"]["value"] == 1
    caution = next(row for row in body["recommendation_distribution"] if row["verdict"] == RecommendationVerdict.BUY_WITH_CAUTION.value)
    assert caution["count"] == 1
    serialized = response.text.lower()
    assert "private allergy note" not in serialized
    assert "private condition note" not in serialized


def test_empty_dashboard_reports_real_zeroes_and_health_is_redacted(client, db_session):
    clear_admin_rate_limits()
    _create_admin(db_session)
    login = _login(client)
    headers = _bearer(login)
    dashboard = client.get("/api/v1/admin/dashboard/metrics", headers=headers)
    assert dashboard.status_code == 200
    assert all(metric["value"] == 0 and metric["status"] == "available" for metric in dashboard.json()["metrics"])
    assert dashboard.json()["recent_activities"][0]["action"] == "admin.login.succeeded"

    health = client.get("/api/v1/admin/dashboard/health", headers=headers)
    assert health.status_code == 200
    health_body = health.json()
    assert health_body["backend"]["status"] == "ok"
    assert health_body["database"]["status"] == "ok"
    assert "database_url" not in health.text.lower()
    assert "secret" not in health.text.lower()


def test_audit_log_pagination_filters_and_immutability(client, db_session):
    clear_admin_rate_limits()
    _create_admin(db_session)
    login = _login(client)
    headers = _bearer(login)
    audit_page = client.get("/api/v1/admin/audit-logs?limit=10&outcome=success", headers=headers)
    assert audit_page.status_code == 200
    assert audit_page.json()["total"] >= 1
    assert "metadata_json" not in audit_page.text
    assert "password_hash" not in audit_page.text

    row = db_session.scalar(select(AuditLog).where(AuditLog.action == "admin.login.succeeded"))
    row.action = "rewritten"
    try:
        db_session.commit()
        assert False, "Audit updates must be rejected by the ORM guard."
    except ValueError as exc:
        assert "immutable" in str(exc)
        db_session.rollback()


def test_phase6b_customer_status_and_session_revocation(client, db_session):
    clear_admin_rate_limits()
    _create_admin(db_session)
    customer = User(
        role=UserRole.CUSTOMER,
        name="Masked Customer",
        email="masked@example.com",
        phone="+919876543210",
        password_hash=hash_password("CustomerPass!2026"),
    )
    db_session.add(customer)
    db_session.flush()
    session = UserSession(
        user_id=customer.id,
        refresh_token_hash="x" * 128,
        device_info="test browser",
        expires_at=utcnow() + timedelta(hours=1),
    )
    db_session.add(session)
    db_session.commit()

    login = _login(client)
    headers = _bearer(login)
    listed = client.get("/api/v1/admin/customers?q=masked", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["phone_masked"] != customer.phone
    assert "3210" in listed.json()["items"][0]["phone_masked"]

    revoke = client.post(f"/api/v1/admin/customers/{customer.id}/revoke-sessions", headers=headers)
    assert revoke.status_code == 200
    assert revoke.json()["revoked_count"] == 1
    db_session.refresh(session)
    assert session.revoked_at is not None

    status_change = client.patch(
        f"/api/v1/admin/customers/{customer.id}/status",
        json={"is_active": False},
        headers=headers,
    )
    assert status_change.status_code == 200
    assert status_change.json()["is_active"] is False
    assert db_session.scalar(select(AuditLog.id).where(AuditLog.action == "customer.account.status_changed")) is not None


def test_phase6b_product_duplicate_barcode_nutrition_and_archive(client, db_session):
    clear_admin_rate_limits()
    _create_admin(db_session)
    headers = _bearer(_login(client))
    payload = {
        "barcode": "8901058885859",
        "name": "Oats Biscuit",
        "brand": "Test Brand",
        "category": "biscuits",
        "quantity_text": "200 g",
        "nutrition_basis": "per_100g",
        "verification_status": "verified",
        "ingredients_raw": "oats, sugar",
        "allergens": ["gluten"],
        "additives": [],
        "data_sources": ["label"],
        "nutrition_facts": [
            {"nutrient_key": "protein", "value": None, "unit": "g", "basis": "per_100g", "status": "unavailable", "source": "manual", "confidence": None}
        ],
    }
    created = client.post("/api/v1/admin/products", json=payload, headers=headers)
    assert created.status_code == 201
    assert created.json()["nutrition_facts"][0]["value"] is None

    duplicate = client.post("/api/v1/admin/products", json=payload, headers=headers)
    assert duplicate.status_code == 409

    product_id = created.json()["id"]
    bad_barcode = client.put(
        f"/api/v1/admin/products/{product_id}",
        json={**payload, "barcode": "123"},
        headers=headers,
    )
    assert bad_barcode.status_code == 422

    archived = client.post(f"/api/v1/admin/products/{product_id}/archive", headers=headers)
    assert archived.status_code == 200
    assert archived.json()["is_archived"] is True
    assert db_session.scalar(select(AuditLog.id).where(AuditLog.action == "product.archived")) is not None


def test_phase6b_kb_entries_and_nutrition_correction_review(client, db_session, tmp_path, monkeypatch):
    # The admin endpoint also writes a KB file. Isolate that side effect along with SQLite.
    from app.ml import knowledge_base
    kb_path = tmp_path / "knowledge_base.json"
    kb_path.write_bytes(knowledge_base.KB_PATH.read_bytes())
    monkeypatch.setattr(knowledge_base, "KB_PATH", kb_path)
    clear_admin_rate_limits()
    super_admin = _create_admin(db_session)
    headers = _bearer(_login(client))
    ingredient = client.post(
        "/api/v1/admin/ingredients",
        json={
            "canonical_name": "Test oats",
            "aliases": ["oats"],
            "category": "cereal",
            "is_vegan": True,
            "is_vegetarian": True,
            "description": "A test ingredient description.",
            "allergen_associations": [],
            "evidence_references": ["test-reference"],
            "verification_status": "verified",
        },
        headers=headers,
    )
    assert ingredient.status_code == 201
    assert db_session.scalar(select(IngredientReference.id).where(IngredientReference.canonical_name == "Test oats")) is not None

    additive = client.post(
        "/api/v1/admin/additives",
        json={
            "code": "E999",
            "e_code": "E999",
            "name": "Test additive",
            "alternative_names": ["Test stabilizer"],
            "functional_class": "stabilizer",
            "purpose_explanation": "Provides a neutral test processing purpose.",
            "dietary_considerations": ["verify local source"],
            "evidence_references": ["test-reference"],
            "verification_status": "verified",
        },
        headers=headers,
    )
    assert additive.status_code == 201

    allergen = client.post(
        "/api/v1/admin/allergens",
        json={
            "code": "test_gluten",
            "name": "Test gluten",
            "synonyms": ["wheat"],
            "category": "priority",
            "associated_ingredients": ["wheat"],
            "explicit_declarations": ["contains wheat"],
            "precautionary_declarations": ["may contain wheat"],
            "evidence_references": ["test-reference"],
            "verification_status": "verified",
        },
        headers=headers,
    )
    assert allergen.status_code == 201

    product = Product(name="Correction product", barcode="8901058885856")
    customer = User(
        role=UserRole.CUSTOMER,
        name="Submitter",
        email="submitter@example.com",
        phone="+919876543211",
        password_hash=hash_password("CustomerPass!2026"),
    )
    db_session.add_all([product, customer])
    db_session.flush()
    correction = NutritionCorrection(
        product_id=product.id,
        submitted_by_user_id=customer.id,
        field_name="protein",
        old_value="5",
        new_value="7.5",
        status="pending",
        reason="Verified against the original label.",
        unit="g",
        basis="per_100g",
        evidence_paths=["test-label.png"],
    )
    db_session.add(correction)
    db_session.commit()

    approved = client.post(
        f"/api/v1/admin/nutrition-corrections/{correction.id}/approve",
        json={"review_reason": "Label evidence is clear and consistent."},
        headers=headers,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    fact = db_session.scalar(select(ProductNutritionFact).where(ProductNutritionFact.product_id == product.id))
    assert fact is not None
    assert float(fact.value) == 7.5
    assert fact.status.value == "verified"
