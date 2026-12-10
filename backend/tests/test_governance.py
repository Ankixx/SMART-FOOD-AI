"""Phase 6C permission, rule history and trusted model regression tests."""
from test_admin import _create_admin, _login, _bearer
from app.api.v1.admin import clear_admin_rate_limits
from app.db.models import AdminRole
from app.recommendations.rules_config import get_active_rules_record

def test_rule_history_activation_and_safeguards(client, db_session):
    clear_admin_rate_limits()
    _create_admin(db_session)
    headers = _bearer(_login(client))
    url = "/api/v1/admin/governance/rules"
    base = client.get(url, headers=headers).json()["defaults"]
    changed = {**base, "per_100g": {**base["per_100g"], "high_sugar_g": 12}}
    created = client.post(url, headers=headers, json={"version_tag":"test-v1","rules_config":changed})
    assert created.status_code == 201, created.text
    assert client.post(url+"/test-v1/activate",headers=headers).status_code == 200
    assert get_active_rules_record(db_session)[2].per_100g.high_sugar_g == 12
    assert client.post(url,headers=headers,json={"version_tag":"bad","rules_config":{**base,"allergen_alias_map":{}}}).status_code==422
    assert client.post(url,headers=headers,json={"version_tag":"test-v2","parent_version":"test-v1","rules_config":base}).status_code==201
    assert client.post(url+"/test-v2/activate",headers=headers).status_code==200
    assert client.post(url+"/test-v1/activate",headers=headers).status_code==200
    assert client.post(url+"/test-v1/deactivate",headers=headers).status_code==200
    assert get_active_rules_record(db_session)[0] is None

def test_model_governance_trust_threshold_and_permissions(client, db_session):
    clear_admin_rate_limits()
    _create_admin(db_session)
    headers = _bearer(_login(client))
    root="/api/v1/admin/governance"
    items=client.get(root+"/models",headers=headers).json()["items"]
    assert len(items)>=2
    assert all(x["metrics"]["accuracy"]>0 and x["verified"] for x in items)
    target=root+"/models/nova_tfidf_logreg/activate"
    payload={"version_tag":"v1.0.0","confidence_threshold":0.6,"reason":"Review threshold"}
    assert client.post(target,headers=headers,json=payload).status_code==200
    from app.ml.governance import runtime_entry
    assert runtime_entry("nova_tfidf_logreg")["confidence_threshold"]==0.6
    assert client.post(target,headers=headers,json={**payload,"version_tag":"unknown"}).status_code==422
    assert client.post(target,headers=headers,json={**payload,"confidence_threshold":0.1}).status_code==422
    assert client.get(root+"/history",headers=headers).json()["items"]
    manager=_create_admin(db_session,AdminRole.PRODUCT_MANAGER.value,"manager@example.com")
    manager_headers=_bearer(_login(client,manager.email))
    assert client.post(target,headers=manager_headers,json=payload).status_code==403
    assert client.get(root+"/models").status_code==401

def test_results_match_stored_metrics(client, db_session):
    clear_admin_rate_limits()
    _create_admin(db_session)
    headers=_bearer(_login(client))
    response=client.get("/api/v1/admin/governance/results",headers=headers)
    assert response.status_code==200
    charts={x["key"]:x for x in response.json()["charts"]}
    from app.ml.governance import inventory
    assert charts["accuracy"]["rows"][0]["value"]==100*inventory()[0]["metrics"]["accuracy"]
    assert charts["confidence"]["rows"]==[]
    assert charts["nova_tfidf_logreg_confusion"]["labels"]==inventory()[0]["metrics"]["labels"]


def test_admin_rule_activation_changes_customer_recommendation(client, db_session):
    clear_admin_rate_limits()
    _create_admin(db_session)
    headers = _bearer(_login(client))
    url = "/api/v1/admin/governance/rules"
    base = client.get(url, headers=headers).json()["defaults"]

    from test_recommendations import _make_product

    eval_payload = {
        "product_payload": _make_product(
            name="Governance Test Biscuits",
            sugars=10.0,
            completeness=0.85,
        )
    }
    baseline = client.post("/api/v1/recommendations/evaluate", json=eval_payload)
    assert baseline.status_code == 200
    assert baseline.json()["verdict"] == "BUY — CONDITIONAL CHOICE"

    stricter = {**base, "per_100g": {**base["per_100g"], "high_sugar_g": 8.0}}
    assert client.post(url, headers=headers, json={"version_tag": "strict-sugar-v1", "rules_config": stricter}).status_code == 201
    assert client.post(url + "/strict-sugar-v1/activate", headers=headers).status_code == 200

    updated = client.post("/api/v1/recommendations/evaluate", json=eval_payload)
    assert updated.status_code == 200
    assert updated.json()["verdict"] == "BUY WITH CAUTION"
    assert updated.json()["rule_version"] == "strict-sugar-v1"

    assert client.post(url + "/strict-sugar-v1/deactivate", headers=headers).status_code == 200
    restored = client.post("/api/v1/recommendations/evaluate", json=eval_payload)
    assert restored.status_code == 200
    assert restored.json()["verdict"] == "BUY — CONDITIONAL CHOICE"


def test_analyst_cannot_mutate_rules_or_models(client, db_session):
    clear_admin_rate_limits()
    analyst = _create_admin(db_session, AdminRole.ANALYST.value, "analyst-gov@example.com")
    headers = _bearer(_login(client, analyst.email))
    assert client.get("/api/v1/admin/governance/models", headers=headers).status_code == 200
    assert client.get("/api/v1/admin/governance/rules", headers=headers).status_code == 403
    assert client.post("/api/v1/admin/governance/rules/v1/activate", headers=headers).status_code == 403
    assert client.post(
        "/api/v1/admin/governance/models/nova_tfidf_logreg/activate",
        headers=headers,
        json={"version_tag": "v1.0.0", "confidence_threshold": 0.6, "reason": "Unauthorized attempt"},
    ).status_code == 403
