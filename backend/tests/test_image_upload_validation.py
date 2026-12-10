"""Regression tests for image upload MIME, signature, and decode validation."""

from io import BytesIO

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


def test_lab_pdf_extracts_printed_text_only_with_consent(client):
    from app.api.v1.deps import get_current_user
    from reportlab.pdfgen import canvas

    # Authentication is exercised separately. This checks the consent and file boundary.
    client.app.dependency_overrides[get_current_user] = lambda: object()
    buffer = BytesIO()
    document = canvas.Canvas(buffer, pageCompression=1)
    document.drawString(40, 750, "Hemoglobin 13.1")
    document.save()
    files = {"file": ("report.pdf", buffer.getvalue(), "application/pdf")}
    path = "/api/v1/wellness/lab-report"
    assert client.post(path, files=files).status_code == 403
    consent = {"consent_granted": "true"}
    response = client.post(path, files=files, data=consent)
    assert response.status_code == 200
    marker = response.json()["extracted"]["markers"][0]
    assert marker["value"] == 13.1 and marker["unit"] is None
    invalid = {"file": ("report.pdf", b"plain text", "application/pdf")}
    assert client.post(path, files=invalid, data=consent).status_code == 400
