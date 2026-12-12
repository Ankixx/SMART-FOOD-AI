from types import SimpleNamespace

from app.api.v1.deps import get_current_user
from app.api.v1.wellness import _extract_medicine_fields


def test_medicine_name_lookup_requires_consent_and_limits_claims(client, monkeypatch):
    client.app.dependency_overrides[get_current_user] = lambda: object()

    def forbidden_request(*_args, **_kwargs):
        raise AssertionError("Medicine names must not be sent without consent.")

    monkeypatch.setattr("app.api.v1.wellness.httpx.get", forbidden_request)
    no_consent = client.get(
        "/api/v1/wellness/medicine-search",
        params={"q": "example medicine", "external_lookup_consent": "false"},
    )
    assert no_consent.status_code == 200
    assert no_consent.json()["status"] == "consent_required"

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "drugGroup": {
                    "conceptGroup": [{
                        "conceptProperties": [{
                            "name": "Example Medicine 10 MG Oral Tablet",
                            "rxcui": "123456",
                            "tty": "SCD",
                        }]
                    }]
                }
            }

    requested = {}

    def fake_request(url, **kwargs):
        requested["url"] = url
        requested.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr("app.api.v1.wellness.httpx.get", fake_request)
    result = client.get(
        "/api/v1/wellness/medicine-search",
        params={"q": "example medicine 10 mg", "external_lookup_consent": "true"},
    )
    body = result.json()
    assert result.status_code == 200
    assert requested["url"] == "https://rxnav.nlm.nih.gov/REST/drugs.json"
    assert body["matches"][0]["rxcui"] == "123456"
    assert body["medical_information"]["status"] == "unavailable"
    assert "does not confirm an Indian product" in body["limitations"]


def test_medicine_packaging_ocr_marks_values_provisional(client, monkeypatch):
    client.app.dependency_overrides[get_current_user] = lambda: object()
    monkeypatch.setattr(
        "app.api.v1.wellness.run_hybrid_ocr",
        lambda _image: SimpleNamespace(
            text="Brand Alpha 500 mg\nComposition: ingredient X\nStore below 25 C",
            selected_engine="test-ocr",
            mean_confidence=0.8,
            timings_ms={"total": 12},
        ),
    )
    from io import BytesIO
    from PIL import Image

    buffer = BytesIO()
    Image.new("RGB", (32, 32), color="white").save(buffer, format="JPEG")
    response = client.post(
        "/api/v1/wellness/medicine-scan",
        files={"file": ("medicine.jpg", buffer.getvalue(), "image/jpeg")},
    )

    assert response.status_code == 200
    assert response.json()["source_type"] == "ocr_provisional"
    assert response.json()["extracted"]["medicine_name"] == "Brand Alpha 500 mg"
    assert response.json()["extracted"]["strength"] == "500 mg"
    assert response.json()["ocr_timings_ms"] == {"total": 12}


def test_medicine_packaging_extracts_printed_composition_without_medical_claims():
    fields = _extract_medicine_fields(
        "Diclofenac Diethylamine, Virgin Linseed Oil, Menthol & "
        "Methyl Salicylate Gel\n"
        "Composition: Diclofenac Diethylamine, Virgin Linseed Oil, "
        "Menthol & Methyl Salicylate\n"
        "For external use only"
    )

    assert fields["medicine_name"].startswith("Diclofenac Diethylamine")
    assert fields["active_ingredients"] == (
        "Diclofenac Diethylamine, Virgin Linseed Oil, "
        "Menthol & Methyl Salicylate"
    )
