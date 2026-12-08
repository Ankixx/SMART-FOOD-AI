"""Tests for Phase 1 health endpoints, OpenAPI schema, and ORM metadata."""

from app.db.base import Base
import app.db.models  # noqa: F401
from app.db.models import DataStatus, Product, ProductNutritionFact, RecommendationVerdict


def test_health_endpoint(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["app_name"] == "SmartFood AI API"


def test_readiness_endpoint_with_test_db(client):
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "database": "connected",
        "database_error": None,
    }


def test_openapi_schema_available(client):
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert spec["info"]["title"] == "SmartFood AI API"
    assert "/api/v1/health" in spec["paths"]


def test_core_tables_registered():
    expected_tables = {
        "users",
        "user_sessions",
        "email_verification_tokens",
        "privacy_consents",
        "health_profiles",
        "family_profiles",
        "products",
        "product_nutrition_facts",
        "ingredients",
        "additives",
        "allergen_references",
        "nutrition_corrections",
        "recommendation_rule_versions",
        "scans",
        "recommendations",
        "saved_products",
        "grocery_lists",
        "grocery_list_items",
        "notifications",
        "complaints",
        "ml_model_versions",
        "feature_flags",
        "announcements",
        "apk_releases",
        "website_contents",
        "audit_logs",
        "api_usage_logs",
        "error_logs",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))


def test_missing_nutrient_remains_null_not_zero(db_session):
    product = Product(name="Test Biscuit", brand="Sample", source_primary="manual")
    db_session.add(product)
    db_session.flush()

    fact = ProductNutritionFact(
        product_id=product.id,
        nutrient_key="trans_fat_g",
        value=None,
        unit="g",
        basis="per_100g",
        status=DataStatus.UNAVAILABLE,
        source="manual",
    )
    db_session.add(fact)
    db_session.commit()
    db_session.refresh(fact)

    assert fact.value is None
    assert fact.status == DataStatus.UNAVAILABLE


def test_recommendation_verdict_enum_values():
    assert [v.value for v in RecommendationVerdict] == [
        "BUY — CONDITIONAL CHOICE",
        "BUY WITH CAUTION",
        "AVOID BUYING",
        "VERIFY BEFORE BUYING",
    ]
