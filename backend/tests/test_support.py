from datetime import datetime, timezone
from io import BytesIO

from pypdf import PdfReader
from test_admin import _bearer, _create_admin, _login
from test_saved_products import _register_and_headers
from test_image_upload_validation import _make_image_bytes
from app.api.v1.admin import clear_admin_rate_limits
from app.api.v1.auth import clear_auth_rate_limits
from app.db.models import PrivacyConsent, Scan, User
from app.services.report_pdf import generate_analysis_report_pdf
from sqlalchemy import select

BASE = "/api/v1"
ADMIN = BASE + "/admin/support"
SAMPLE = {"category": "quality_issue", "description": "The seal arrived broken.", "product_name": "Oats"}


def customer(client, n):
    clear_auth_rate_limits()
    return _register_and_headers(client, f"user{n}@example.com", f"+1555200000{n}")


def staff(client, db, role="super_admin", email="root@example.com"):
    clear_admin_rate_limits()
    admin = _create_admin(db, role=role, email=email)
    headers = _bearer(_login(client, email))
    headers["X-CSRF-Token"] = client.cookies.get("smartfood_admin_csrf")
    return str(admin.id), headers


def test_customer_submission_review_and_notification_history(client, db_session):
    owner = customer(client, 1)
    other = customer(client, 2)
    initial_unread = client.get(BASE+"/notifications", headers=owner).json()["unread_count"]
    other_unread = client.get(BASE+"/notifications", headers=other).json()["unread_count"]
    url = BASE + "/complaints"
    r = client.post(url, headers=owner, json=SAMPLE)
    assert r.status_code == 201
    case_id = r.json()["id"]
    draft = client.post(url, headers=owner, json={**SAMPLE, "is_draft": True}).json()
    reviewer, headers = staff(client, db_session, "complaint_reviewer")
    listing = client.get(ADMIN+"/complaints?q=Oats&limit=1", headers=headers).json()
    assert listing["total"] == 1 and listing["items"][0]["id"] == case_id
    case_url = ADMIN+"/complaints/"+case_id
    assert client.get(ADMIN+"/complaints/"+draft["id"], headers=headers).status_code == 404
    assert client.patch(case_url, headers={"Authorization":headers["Authorization"]}, json={"note":"internal"}).status_code == 403
    def change(**fields):
        updated = client.get(case_url, headers=headers).json()["updated"]
        return client.patch(case_url, headers=headers, json={**fields, "expected_updated":updated})
    assert change(reviewer=reviewer, status="Under review", note="internal only").status_code == 200
    assert change(status="Under review").status_code == 409
    assert change(status="Additional information required", response="Please add evidence.").status_code == 200
    assert change(status="Under review").status_code == 200
    assert change(status="Resolved").status_code == 422
    assert change(status="Resolved", response="Seal reviewed.").status_code == 200
    detail = client.get(case_url, headers=headers).json()
    assert detail["resolution"] == "Seal reviewed." and len(detail["history"]) == 4
    assert detail["history"][0]["note"] == "internal only"
    assert client.get(case_url+"/pdf", headers=headers).content.startswith(b"%PDF")
    assert client.get(url+"/"+case_id+"/pdf", headers=other).status_code == 404
    assert client.get(url+"/"+case_id+"/pdf", headers=owner).content.startswith(b"%PDF")
    assert client.delete(url+"/"+case_id, headers=owner).status_code == 409
    notices = client.get(BASE+"/notifications", headers=owner).json()
    assert notices["unread_count"] == initial_unread + 5 and "internal only" not in str(notices)
    mark = BASE+"/notifications/"+notices["items"][0]["id"]+"/read"
    assert client.patch(mark, headers=other).status_code == 404
    assert client.patch(mark, headers=owner).json()["is_read"]
    _, analyst = staff(client, db_session, "analyst", "analyst@example.com")
    metrics = client.get(ADMIN+"/analytics", headers=analyst).json()
    assert metrics["total"] == metrics["resolved"] == sum(metrics["resolutions"].values()) == 1
    assert metrics["average_resolution_hours"] >= 0 and metrics["category"] == {"quality_issue":1}
    assert metrics["notifications"] == {"Read":1,"Unread":initial_unread + other_unread + 4}
    assert client.get(ADMIN+"/analytics?end=2001-01-01", headers=analyst).json()["total"] == 0
    for endpoint in ("reports","complaints","notifications"):
        assert client.get(ADMIN+"/"+endpoint, headers=analyst).status_code == 403


def test_evidence_is_case_scoped(client, db_session, tmp_path, monkeypatch):
    for module in ("support", "complaints"):
        monkeypatch.setattr(f"app.api.v1.{module}._UPLOAD_ROOT", tmp_path)
    owner = customer(client, 1)
    case_id = client.post(BASE+"/complaints",headers=owner,json=SAMPLE).json()["id"]
    path = "/complaints/"+case_id
    content = _make_image_bytes("PNG")
    assert client.post(BASE+path+"/evidence", headers=owner, files={"file":("seal.png",content,"image/png")}).status_code == 200
    reviewer, headers = staff(client, db_session, "complaint_reviewer")
    updated = client.get(ADMIN+path, headers=headers).json()["updated"]
    assignment = {"reviewer":reviewer, "expected_updated":updated}
    assert client.patch(ADMIN+path, headers=headers,json=assignment).status_code == 200
    assert client.patch(ADMIN+path, headers=headers,json=assignment).status_code == 409
    url = ADMIN+path+"/evidence/0"
    assert client.get(url, headers=headers).content == content
    _, second = staff(client, db_session,"complaint_reviewer","reviewer2@example.com")
    assert client.get(url, headers=second).status_code == 404
    assert client.get(url, headers=owner).status_code in (401,403)
    assert client.get(ADMIN+path+"/evidence/1", headers=headers).status_code == 404


def test_report_preview_pdf_and_permissions(client, db_session):
    owner = customer(client, 1)
    initial_total = client.get(BASE+"/notifications", headers=owner).json()["total"]
    r = client.post(BASE+"/reports", headers=owner,json={"product_name":"Oats","analysis_payload":{
        "ingredients_text":"Oats", "recommendation":{"explanation":"private advice"}}})
    assert r.status_code == 201
    url = ADMIN+"/reports/"+r.json()["id"]
    _, headers = staff(client, db_session)
    assert client.get(ADMIN+"/reports?q=Oats",headers=headers).json()["total"] == 1
    preview = client.get(url,headers=headers).json()
    assert preview["ingredients_text"] == "Oats" and "private advice" not in str(preview)
    assert client.get(url+"/pdf",headers=headers).content.startswith(b"%PDF")
    assert client.get(ADMIN+"/notifications",headers=headers).json()["total"] == initial_total + 1
    assert client.get(BASE+"/notifications",headers=owner).json()["items"][0]["title"] == "Report available"
    _, reviewer = staff(client,db_session,"complaint_reviewer","reviewer@example.com")
    assert client.get(url+"/pdf",headers=reviewer).status_code == 404
    assert client.get(ADMIN+"/reports",headers=reviewer).json()["total"] == 0
    _, manager = staff(client,db_session,"product_manager","product@example.com")
    assert client.get(ADMIN+"/complaints",headers=manager).status_code == 403


def test_family_report_sections_require_family_consent(client, db_session):
    owner = customer(client, 3)
    user = db_session.scalar(select(User).where(User.email == "user3@example.com"))
    payload = {
        "product_name": "Oats",
        "analysis_payload": {
            "family_analysis": {
                "overall_verdict": "AVOID BUYING",
                "overall_summary": "A family member has a peanut allergy.",
                "profile_count": 2,
                "profiles": [
                    {
                        "profile_label": "Private Child (Child)",
                        "verdict": "AVOID BUYING",
                        "allergy_concerns": [
                            {"severity": "critical", "allergen": "peanuts", "reason": "Contains peanuts"}
                        ],
                    }
                ],
            }
        },
    }

    without_consent = client.post(BASE + "/reports", headers=owner, json=payload)
    assert without_consent.status_code == 201
    assert "family_analysis" not in without_consent.json()["report_payload"]

    db_session.add(
        PrivacyConsent(
            user_id=user.id,
            consent_type="family_profiles",
            granted=True,
        )
    )
    db_session.commit()
    with_consent = client.post(BASE + "/reports", headers=owner, json=payload)
    assert with_consent.status_code == 201
    family = with_consent.json()["report_payload"]["family_analysis"]
    assert family["profiles"][0]["profile_label"] == "Private Child (Child)"
    assert family["profiles"][0]["allergy_concerns"][0]["reason"] == "Contains peanuts"


def test_analysis_pdf_renders_comparison_chart_family_and_alternatives():
    pdf = generate_analysis_report_pdf(
        {
            "product_name": "Oat Snack",
            "data_source": "Local catalog",
            "ingredients_text": "Whole oats",
            "nutrients": [{"name": "Energy", "value": 410, "unit": "kcal", "status": "verified"}],
            "explicit_allergens": ["peanuts"],
            "additives": [{"code": "INS 322", "name": "Lecithins", "purpose": "Emulsifier"}],
            "ml_predictions": {"nova_class": 3, "nutrition_grade": "B"},
            "recommendation": {"verdict": "VERIFY BEFORE BUYING", "explanation": "Review the label."},
            "family_analysis": {
                "overall_verdict": "AVOID BUYING",
                "overall_summary": "An allergy warning applies to one family member.",
                "profiles": [
                    {
                        "profile_label": "Private Child (Child)",
                        "verdict": "AVOID BUYING",
                        "allergy_concerns": [
                            {"severity": "critical", "reason": "Contains peanuts"}
                        ],
                    }
                ],
            },
            "comparison": {
                "ranking_status": "comparable",
                "conclusion": "Oat Snack has less sugar.",
                "products": [
                    {
                        "name": "Oat Snack",
                        "nutrition_basis": "per_100g",
                        "completeness_ratio": 0.9,
                        "metrics": {"energy_kcal": 410, "total_sugars_g": 8},
                        "metric_units": {"energy_kcal": "kcal", "total_sugars_g": "g"},
                    },
                    {
                        "name": "Sweet Snack",
                        "nutrition_basis": "per_100g",
                        "completeness_ratio": 0.9,
                        "metrics": {"energy_kcal": 450, "total_sugars_g": 18},
                        "metric_units": {"energy_kcal": "kcal", "total_sugars_g": "g"},
                    },
                ],
            },
            "healthier_alternatives": [
                {"name": "Wholegrain Snack", "reasons": ["Lower total sugars"], "source": "Local catalog"}
            ],
            "information_sources": ["Local catalog"],
            "data_limitations": ["Label values may be provisional."],
        },
        report_code="SF-TEST",
        created_at=datetime.now(timezone.utc),
    )
    text = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf)).pages)

    assert pdf.startswith(b"%PDF")
    assert "Nutrient Charts" in text
    assert "Side-by-Side Product Comparison" in text
    assert "Private Child (Child)" in text
    assert "Allergy warning: Contains peanuts" in text
    assert "Wholegrain Snack" in text
    assert "Label values may be provisional." in text


def test_linked_scan_report_and_rejection(client, db_session):
    owner = customer(client, 1)
    user = db_session.scalar(select(User).where(User.email == "user1@example.com"))
    scan = Scan(user_id=user.id, scan_type="barcode")
    db_session.add(scan)
    db_session.commit()
    scan_id = str(scan.id)
    case = client.post(BASE+"/complaints", headers=owner, json={**SAMPLE, "scan_id":scan_id}).json()
    report = client.post(BASE+"/reports", headers=owner, json={"scan_id":scan_id}).json()
    reviewer, headers = staff(client, db_session, "complaint_reviewer")
    path = ADMIN+"/complaints/"+case["id"]
    detail = client.get(path, headers=headers).json()
    assert [r["id"] for r in detail["reports"]] == [report["id"]]
    assert client.get(ADMIN+"/reports/"+report["id"]+"/pdf", headers=headers).status_code == 200
    assert client.patch(path, headers=headers, json={"reviewer":reviewer, "status":"Under review",
                        "expected_updated":detail["updated"]}).status_code == 200
    updated = client.get(path, headers=headers).json()["updated"]
    assert client.patch(path, headers=headers, json={"status":"Rejected", "expected_updated":updated,
                        "response":"Evidence reviewed."}).status_code == 200
    notices = client.get(BASE+"/notifications", headers=owner).json()["items"]
    assert sum(n["title"] == "Complaint rejected" for n in notices) == 1


def test_checkpoint_default_rules_and_protected_fields(client, db_session):
    _, headers = staff(client, db_session)
    path = BASE+"/admin/governance/"
    rules = client.get(path+"rules", headers=headers).json()
    assert rules["items"] == [] and rules["active_version"] == "rules-v1.0.0"
    for field, value in (("critical_nutrients", []), ("allergen_alias_map", {})):
        changed = {**rules["defaults"], field:value}
        assert client.post(path+"rules", headers=headers, json={"version_tag":"invalid","rules_config":changed}).status_code == 422
    for endpoint in ("models","results"):
        assert client.get(path+endpoint, headers=headers).status_code == 200
