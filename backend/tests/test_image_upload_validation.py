"""Regression tests for image upload MIME, signature, and decode validation."""

from io import BytesIO
from types import SimpleNamespace

from PIL import Image


def _make_image_bytes(fmt: str) -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", (64, 64), color=(255, 255, 255))
    img.save(buf, format=fmt)
    return buf.getvalue()


def test_rejects_unsupported_mime_types(client):
    jpeg_bytes = _make_image_bytes("JPEG")

    for endpoint in ("/api/v1/analysis/label-image", "/api/v1/products/fuse-image"):
        resp_octet = client.post(
            endpoint,
            files={"file": ("photo.jpg", jpeg_bytes, "application/octet-stream")},
        )
        assert resp_octet.status_code == 400
        assert "Unsupported image content type" in resp_octet.json()["detail"]

        resp_heic = client.post(
            endpoint,
            files={"file": ("photo.heic", jpeg_bytes, "image/heic")},
        )
        assert resp_heic.status_code == 400
        assert "Unsupported image content type" in resp_heic.json()["detail"]


def test_accepts_valid_jpeg_png_webp_images(client):
    cases = [
        ("label.jpg", _make_image_bytes("JPEG"), "image/jpeg"),
        ("label.jpg", _make_image_bytes("JPEG"), "image/jpeg; charset=utf-8"),
        ("label.png", _make_image_bytes("PNG"), "image/png"),
        ("label.webp", _make_image_bytes("WEBP"), "image/webp"),
    ]
    for filename, payload, mime in cases:
        resp_analysis = client.post(
            "/api/v1/analysis/label-image",
            files={"file": (filename, payload, mime)},
        )
        assert resp_analysis.status_code == 200, f"analysis failed for {mime}: {resp_analysis.text}"

        resp_fuse = client.post(
            "/api/v1/products/fuse-image",
            data={"vision_consent": "false"},
            files={"file": (filename, payload, mime)},
        )
        assert resp_fuse.status_code == 200, f"fuse failed for {mime}: {resp_fuse.text}"


def test_rejects_corrupted_images_even_with_valid_signature(client):
    corrupted_payloads = [
        ("bad.jpg", b"\xff\xd8\xff\xe0\x00\x10JFIFcorrupted-jpeg-data", "image/jpeg"),
        ("bad.png", b"\x89PNG\r\n\x1a\ncorrupted-png-data", "image/png"),
        ("bad.webp", b"RIFF\x20\x00\x00\x00WEBPcorrupted-webp", "image/webp"),
        ("empty.jpg", b"", "image/jpeg"),
    ]
    for endpoint in ("/api/v1/analysis/label-image", "/api/v1/products/fuse-image"):
        for filename, payload, mime in corrupted_payloads:
            resp = client.post(
                endpoint,
                files={"file": (filename, payload, mime)},
            )
            assert resp.status_code == 400, f"Expected 400 for {filename} on {endpoint}, got {resp.status_code}"


def test_declared_image_type_must_match_bytes(client):
    response = client.post(
        "/api/v1/analysis/label-image",
        files={"file": ("label.jpg", _make_image_bytes("PNG"), "image/jpeg")},
    )
    assert response.status_code == 400


def test_retired_medical_document_endpoints_are_not_registered(client):
    assert client.post("/api/v1/wellness/lab-report").status_code == 404
    assert client.post("/api/v1/wellness/medical-document").status_code == 404


def test_front_packaging_extracts_provisional_metadata_and_returns_catalog_candidates(
    client, monkeypatch
):
    from app.api.v1.products import _extract_front_package_metadata

    text = "Cocoa Bar\nBrand: Good Bites\nFlavour: Cocoa\nVariant: Chocolate\n40 g"
    assert _extract_front_package_metadata(text) == {
        "product_name": "Cocoa Bar",
        "brand": "Good Bites",
        "flavour": "Cocoa",
        "variant": "Chocolate",
        "quantity_text": "40 g",
    }
    monkeypatch.setattr(
        "app.api.v1.products.run_hybrid_ocr",
        lambda _image: SimpleNamespace(
            text=text,
            selected_engine="test-ocr",
            timings_ms={},
            selected_variant="test",
            mean_confidence=0.82,
            warnings=[],
        ),
    )
    candidate = {
        "name": "Cocoa Bar",
        "brand": "Good Bites",
        "barcode": "1234567890123",
        "source_metadata": {"source": "open_food_facts"},
    }
    calls = []

    def fake_search(**kwargs):
        calls.append(kwargs)
        return {"products": [candidate], "warning": None}

    monkeypatch.setattr("app.api.v1.products.search_products", fake_search)
    response = client.post(
        "/api/v1/products/fuse-image",
        data={"image_mode": "front_packaging", "vision_consent": "false"},
        files={"file": ("front.jpg", _make_image_bytes("JPEG"), "image/jpeg")},
    )
    assert response.status_code == 200
    front = response.json()["front_packaging"]
    assert front["metadata_status"] == "provisional_ocr"
    assert front["candidate_selection_required"] is True
    assert front["candidates"][0]["barcode"] == candidate["barcode"]
    assert calls[0]["query"] == "Cocoa Bar"
    assert calls[0]["brand"] == "Good Bites"

    monkeypatch.setattr(
        "app.api.v1.products.search_products",
        lambda **_kwargs: {"products": [], "warning": "Open Food Facts unavailable"},
    )
    unknown = client.post(
        "/api/v1/products/fuse-image",
        data={"image_mode": "front_packaging", "vision_consent": "false"},
        files={"file": ("front.jpg", _make_image_bytes("JPEG"), "image/jpeg")},
    )
    assert unknown.status_code == 200
    assert unknown.json()["front_packaging"]["candidates"] == []
    assert "barcode or upload the back label" in unknown.json()["front_packaging"]["next_step"]
