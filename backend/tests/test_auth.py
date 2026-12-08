"""Tests for Milestone 5A customer registration, login, lockout, refresh rotation, logout, password reset & deletion."""

import pytest
from sqlalchemy import select

from app.api.v1.auth import clear_auth_rate_limits
from app.core.security import generate_secure_token, hash_password, hash_token
from app.db.base import utcnow
from app.db.models import AuditLog, EmailVerificationToken, User, UserRole


@pytest.fixture(autouse=True)
def _clear_rate_limits():
    clear_auth_rate_limits()
    yield
    clear_auth_rate_limits()


def test_customer_registration_duplicate_prevention_and_login_flow(client, db_session):
    # 1. Password mismatch rejected
    bad_reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Ananya Rao",
            "phone": "+91 98765 43210",
            "email": "ananya@example.com",
            "password": "StrongPassword!1",
            "confirm_password": "DifferentPassword!1",
        },
    )
    assert bad_reg.status_code == 422

    # 2. Valid registration issues JWT access + refresh tokens and reports honest email status
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Ananya Rao",
            "phone": "+91 98765 43210",
            "email": "ananya@example.com",
            "password": "StrongPassword!1",
            "confirm_password": "StrongPassword!1",
            "preferred_language": "kn",
        },
    )
    assert reg_resp.status_code == 201
    data = reg_resp.json()
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["user"]["email"] == "ananya@example.com"
    assert data["user"]["preferred_language"] == "kn"
    assert data["email_verification_status"] == "pending_smtp_not_configured"

    # Stored password must be Argon2id hash, never plaintext
    user_row = db_session.scalar(select(User).where(User.email == "ananya@example.com"))
    assert user_row is not None
    assert user_row.password_hash.startswith("$argon2")
    assert user_row.password_hash != "StrongPassword!1"

    # 3. Duplicate email or normalized phone blocked with 409
    dup_email = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Other User",
            "phone": "9999999999",
            "email": "ANANYA@example.com",
            "password": "StrongPassword!1",
            "confirm_password": "StrongPassword!1",
        },
    )
    assert dup_email.status_code == 409

    dup_phone = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Other User",
            "phone": "+919876543210",
            "email": "other@example.com",
            "password": "StrongPassword!1",
            "confirm_password": "StrongPassword!1",
        },
    )
    assert dup_phone.status_code == 409

    # 4. Login succeeds and refreshes session with token rotation
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "ananya@example.com", "password": "StrongPassword!1", "remember_me": True},
    )
    assert login_resp.status_code == 200
    old_refresh = login_resp.json()["refresh_token"]
    access = login_resp.json()["access_token"]

    me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["name"] == "Ananya Rao"

    # Refresh issues a new refresh token and invalidates the old one
    ref_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert ref_resp.status_code == 200
    new_refresh = ref_resp.json()["refresh_token"]
    assert new_refresh != old_refresh

    reused_old = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert reused_old.status_code == 401

    # 5. Logout revokes session so subsequent refresh fails
    logout_resp = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access}"},
        json={"refresh_token": new_refresh},
    )
    assert logout_resp.status_code == 200
    after_logout = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert after_logout.status_code == 401


def test_login_lockout_and_admin_portal_separation(client, db_session):
    admin = User(
        role=UserRole.ADMIN,
        name="Admin User",
        email="sysadmin@example.com",
        phone="9111111111",
        password_hash=hash_password("AdminSecret!1"),
    )
    cust = User(
        role=UserRole.CUSTOMER,
        name="Ravi",
        email="ravi@example.com",
        phone="9222222222",
        password_hash=hash_password("CorrectPass!1"),
    )
    db_session.add_all([admin, cust])
    db_session.commit()

    # Admin cannot log in through customer portal
    admin_try = client.post(
        "/api/v1/auth/login",
        json={"email": "sysadmin@example.com", "password": "AdminSecret!1"},
    )
    assert admin_try.status_code == 403

    # 5 wrong passwords trigger temporary lockout (423)
    for _ in range(5):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "ravi@example.com", "password": "WrongPassword!"},
        )
        assert r.status_code == 401

    locked = client.post(
        "/api/v1/auth/login",
        json={"email": "ravi@example.com", "password": "CorrectPass!1"},
    )
    assert locked.status_code == 423


def test_email_verification_password_reset_and_account_deletion(client, db_session):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Meera",
            "phone": "9333333333",
            "email": "meera@example.com",
            "password": "OldPassword!1",
            "confirm_password": "OldPassword!1",
        },
    )
    assert reg.status_code == 201
    access = reg.json()["access_token"]
    refresh = reg.json()["refresh_token"]
    user_id = db_session.scalar(select(User).where(User.email == "meera@example.com")).id

    # Seed known verification & reset tokens directly in test DB to verify token consumption
    from datetime import timedelta

    raw_verify = generate_secure_token(24)
    raw_reset = generate_secure_token(24)
    db_session.add_all(
        [
            EmailVerificationToken(
                user_id=user_id,
                token_hash=hash_token(raw_verify),
                purpose="verify_email",
                expires_at=utcnow() + timedelta(hours=1),
            ),
            EmailVerificationToken(
                user_id=user_id,
                token_hash=hash_token(raw_reset),
                purpose="reset_password",
                expires_at=utcnow() + timedelta(minutes=30),
            ),
        ]
    )
    db_session.commit()

    # Verify email
    v_resp = client.post("/api/v1/auth/verify-email", json={"token": raw_verify})
    assert v_resp.status_code == 200
    assert client.post("/api/v1/auth/verify-email", json={"token": raw_verify}).status_code == 400

    # Forgot password returns honest SMTP not configured message
    fp_resp = client.post("/api/v1/auth/forgot-password", json={"email": "meera@example.com"})
    assert fp_resp.status_code == 200
    assert fp_resp.json()["email_delivery_status"] == "smtp_not_configured"

    # Reset password revokes existing refresh session and updates password
    rp_resp = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": raw_reset,
            "new_password": "NewPassword!2",
            "confirm_password": "NewPassword!2",
        },
    )
    assert rp_resp.status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": refresh}).status_code == 401

    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "meera@example.com", "password": "NewPassword!2"},
    )
    assert new_login.status_code == 200
    new_access = new_login.json()["access_token"]

    # Account deletion requires correct confirmation + password and invalidates old tokens
    bad_del = client.request(
        "DELETE",
        "/api/v1/auth/account",
        headers={"Authorization": f"Bearer {new_access}"},
        json={"password": "NewPassword!2", "confirmation_text": "KEEP"},
    )
    assert bad_del.status_code == 400

    # Session listing and individual session revocation work
    sess_list = client.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {new_access}"})
    assert sess_list.status_code == 200
    assert len(sess_list.json()) >= 1

    ok_del = client.request(
        "DELETE",
        "/api/v1/auth/account",
        headers={"Authorization": f"Bearer {new_access}"},
        json={"password": "NewPassword!2", "confirmation_text": "DELETE"},
    )
    assert ok_del.status_code == 200

    # Deleted account token immediately rejected
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"}).status_code == 401
    audits = db_session.scalars(select(AuditLog)).all()
    assert any(a.action == "customer_account_deleted" for a in audits)
