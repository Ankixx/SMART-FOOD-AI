"""Tests for Argon2 password hashing and JWT access/refresh token helpers."""

import jwt
import pytest

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)


def test_password_hash_and_verify():
    hashed = hash_password("S3cure!SmartFoodPass")
    assert hashed != "S3cure!SmartFoodPass"
    assert verify_password("S3cure!SmartFoodPass", hashed) is True
    assert verify_password("wrong-pass", hashed) is False


def test_access_and_refresh_token_separation():
    access = create_access_token(subject="user-123", role="customer")
    refresh = create_refresh_token(subject="user-123", session_id="sess-456")

    access_payload = decode_access_token(access)
    assert access_payload["sub"] == "user-123"
    assert access_payload["role"] == "customer"
    assert access_payload["type"] == "access"

    refresh_payload = decode_refresh_token(refresh)
    assert refresh_payload["sub"] == "user-123"
    assert refresh_payload["sid"] == "sess-456"
    assert refresh_payload["type"] == "refresh"

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(refresh)
    with pytest.raises(jwt.InvalidTokenError):
        decode_refresh_token(access)


def test_hash_token_is_deterministic_sha256():
    digest_1 = hash_token("abc")
    digest_2 = hash_token("abc")
    assert digest_1 == digest_2
    assert len(digest_1) == 64
