"""Tests for Milestone 5B customer health profiles, privacy consents, family profiles, IDOR & i18n."""


def _register_and_token(client, name, email, phone):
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
    assert resp.status_code == 201
    return resp.json()["access_token"]


def test_health_profile_consent_gate_and_crud(client):
    tok = _register_and_token(client, "Kiran", "kiran@example.com", "9444444441")
    headers = {"Authorization": f"Bearer {tok}"}

    # Without explicit consent, saving health profile is blocked (403)
    blocked = client.put(
        "/api/v1/customer/health-profile",
        headers=headers,
        json={"age": 24, "conditions": ["diabetes"]},
    )
    assert blocked.status_code == 403

    # With explicit consent_granted=True, health profile saves and can be read/deleted
    saved = client.put(
        "/api/v1/customer/health-profile",
        headers=headers,
        json={
            "consent_granted": True,
            "age": 24,
            "weight_kg": 68.5,
            "height_cm": 172.0,
            "blood_group": "B+",
            "conditions": ["diabetes"],
            "allergies": ["peanuts"],
            "dietary_preferences": ["vegetarian"],
            "health_goals": ["reduce_sugar"],
        },
    )
    assert saved.status_code == 200
    assert saved.json()["conditions"] == ["diabetes"]
    assert "excluded from nutritional recommendations" in saved.json()["blood_group_note"].lower()

    fetched = client.get("/api/v1/customer/health-profile", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["allergies"] == ["peanuts"]

    deleted = client.delete("/api/v1/customer/health-profile", headers=headers)
    assert deleted.status_code == 200
    assert client.get("/api/v1/customer/health-profile", headers=headers).json() is None


def test_family_profile_crud_and_idor_isolation(client):
    tok_a = _register_and_token(client, "User A", "usera@example.com", "9444444442")
    tok_b = _register_and_token(client, "User B", "userb@example.com", "9444444443")
    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    blocked = client.post(
        "/api/v1/customer/family-profiles",
        headers=headers_a,
        json={"member_name": "Aarav", "relationship_label": "Child", "allergies": ["peanuts"]},
    )
    assert blocked.status_code == 403
    consent = client.put(
        "/api/v1/customer/consents",
        headers=headers_a,
        json={"consent_type": "family_profiles", "granted": True},
    )
    assert consent.status_code == 200 and consent.json()["granted"] is True

    created = client.post(
        "/api/v1/customer/family-profiles",
        headers=headers_a,
        json={
            "member_name": "Aarav",
            "relationship_label": "Child",
            "age": 8,
            "allergies": ["milk", "peanuts"],
            "dietary_preferences": ["vegetarian"],
        },
    )
    assert created.status_code == 201
    fid = created.json()["id"]

    # User B cannot update or delete User A's family profile (403 IDOR)
    assert (
        client.patch(
            f"/api/v1/customer/family-profiles/{fid}",
            headers=headers_b,
            json={"age": 9},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/v1/customer/family-profiles/{fid}",
            headers=headers_b,
        ).status_code
        == 403
    )

    # User A can update and delete
    upd = client.patch(
        f"/api/v1/customer/family-profiles/{fid}",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"age": 9},
    )
    assert upd.status_code == 200
    assert upd.json()["age"] == 9
    assert (
        client.delete(
            f"/api/v1/customer/family-profiles/{fid}",
            headers={"Authorization": f"Bearer {tok_a}"},
        ).status_code
        == 200
    )


def test_i18n_bundle_endpoints(client):
    for lang in ("en", "kn", "hi"):
        r = client.get(f"/api/v1/customer/i18n/{lang}")
        assert r.status_code == 200
        assert r.json()["language"] == lang
        assert "BUY — CONDITIONAL CHOICE" in r.json()["verdicts"]
