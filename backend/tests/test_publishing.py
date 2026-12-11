"""Isolated synthetic publishing fixtures; no actual public distribution."""
import io
from pathlib import Path
import stat
import zipfile
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import ApkRelease, AuditLog, ContentRevision
from app.services import apk_validation as apk
from test_support import staff, customer

ADMIN = "/api/v1/admin/publishing"
PUBLIC = "/api/v1/public"
RELEASE = dict(version_name="1.0.0", version_code=10, package_name="org.smartfood.app", release_notes="Synthetic test release")
CONTENT = dict(slug="test-about", kind="about", title="About", body="Evidence-based summaries.")
CERT = "a"*64


@pytest.fixture
def setup(client, db_session, tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "apk_storage_dir", str(tmp_path / "apks"))
    monkeypatch.setattr(settings, "apk_approved_package", RELEASE["package_name"])
    monkeypatch.setattr(settings, "apk_approved_cert_sha256", CERT)
    monkeypatch.setattr(settings, "enable_public_apk_downloads", False)
    monkeypatch.setattr(settings, "android_build_tools_dir", "")
    return staff(client, db_session)[1]


def archive(extra=None):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as z:
        z.writestr("AndroidManifest.xml", b"synthetic binary manifest")
        z.writestr("classes.dex", b"synthetic dex")
        if extra:
            z.writestr(extra, b"bad")
    return output.getvalue()


def mock_inspection(monkeypatch, **changes):
    def inspect(path):
        apk.inspect_archive(path)
        result = dict(package_name=RELEASE["package_name"], version_name=RELEASE["version_name"], version_code=10,
                      min_android_sdk=24, certificate_sha256=CERT, is_debug=False,
                      sha256_checksum=apk.checksum(path), file_size_bytes=Path(path).stat().st_size, signature_status="verified")
        result.update(changes)
        return result
    monkeypatch.setattr(apk, "inspect_apk", inspect)


def create_release(client, headers, **changes):
    response = client.post(ADMIN+"/releases", headers=headers, json={**RELEASE, **changes})
    assert response.status_code == 201, response.text
    return response.json()


def upload(client, headers, row, data=None):
    return client.put(ADMIN+f"/releases/{row['id']}/apk?expected_revision={row['revision']}",
                      headers={**headers, "Content-Type":"application/vnd.android.package-archive"}, content=data if data is not None else archive())


def action(client, headers, row, name):
    return client.post(ADMIN+f"/releases/{row['id']}/actions", headers=headers,
                       json=dict(action=name, expected_revision=row["revision"], confirmation=True))


def test_release_creation_metadata_duplicates_and_csrf(client, setup):
    row = create_release(client, setup)
    assert row["status"] == "draft" and row["file_size_bytes"] is None and row["min_android_sdk"] is None
    assert "file_path" not in row and not row["download_available"]
    assert client.post(ADMIN+"/releases",headers=setup,json=RELEASE).status_code == 409
    assert client.post(ADMIN+"/releases",headers=setup,json={**RELEASE,"version_code":-1}).status_code == 422
    assert client.post(ADMIN+"/releases",headers=setup,json={**RELEASE,"package_name":"../bad"}).status_code == 422
    assert client.post(ADMIN+"/releases",headers=setup,json={**RELEASE,"package_name":"org.other.app"}).status_code == 422
    assert client.post(ADMIN+"/releases",headers={"Authorization":setup["Authorization"]},json=RELEASE).status_code == 403
    assert action(client,setup,row,"publish").status_code == 409


@pytest.mark.parametrize("role", ["analyst", "product_manager", "complaint_reviewer", "customer", "anonymous"])
def test_publishing_permissions(client, db_session, setup, role):
    row = create_release(client, setup)
    if role == "customer":
        headers = customer(client, 7)
    elif role == "anonymous":
        headers = {}
    else:
        headers = staff(client, db_session, role, role+"@example.com")[1]
    assert client.post(ADMIN+"/releases",headers=headers,json=RELEASE).status_code in (401,403)
    assert upload(client,headers,row).status_code in (401,403)
    assert action(client,headers,row,"publish").status_code in (401,403)
    assert client.post(ADMIN+"/content",headers=headers,json=CONTENT).status_code in (401,403)
    assert client.get(ADMIN+f"/releases/{row['id']}/download",headers=headers).status_code in (401,403)


@pytest.mark.parametrize("entry", ["../escape", "/absolute", "C:/windows", "folder\\escape", "AndroidManifest.xml"])
def test_unsafe_archive_rejected(tmp_path, entry):
    file = tmp_path/"unsafe.apk"
    # ZipFile normalizes Windows separators when constructing a new archive.
    data = archive(entry.replace("\\", "/"))
    if "\\" in entry:
        data = data.replace(entry.replace("\\", "/").encode(), entry.encode())
    file.write_bytes(data)
    with pytest.raises(HTTPException, match="Malformed or unsafe"):
        apk.inspect_archive(file)


def test_symlink_and_zip_bomb_rejected(tmp_path):
    for mode in ("symlink", "bomb", "missing", "corrupt"):
        path = tmp_path/(mode+".apk")
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
            if mode != "missing":
                z.writestr("AndroidManifest.xml", "manifest")
            z.writestr("classes.dex", "dex")
            if mode == "symlink":
                info = zipfile.ZipInfo("link")
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
                z.writestr(info, "target")
            if mode == "bomb":
                z.writestr("bomb", b"0"*1024*1024)
        if mode == "corrupt":
            data = bytearray(path.read_bytes())
            # Corrupt the first DEFLATE block without changing the ZIP directory.
            data[30+len("AndroidManifest.xml")] = 7
            path.write_bytes(data)
        with pytest.raises(HTTPException):
            apk.inspect_archive(path)


def test_rejected_upload_cleanup_and_missing_tools(client, setup, monkeypatch):
    row = create_release(client, setup)
    assert upload(client,setup,row,b"not an apk").status_code == 422
    assert upload(client,setup,row).status_code == 503
    monkeypatch.setattr(get_settings(),"apk_max_upload_mb",1)
    assert upload(client,setup,row,b"x"*(1024*1024+1)).status_code == 413
    mock_inspection(monkeypatch, package_name="org.unexpected.app")
    assert upload(client,setup,row).status_code == 422
    assert not list(Path(get_settings().apk_storage_dir).glob("*.apk"))
    assert client.get(ADMIN+f"/releases/{row['id']}",headers=setup).json()["revision"] == 1


def test_streamed_upload_limit_and_invalid_signature_leave_draft(client, setup, monkeypatch):
    row = create_release(client, setup)
    monkeypatch.setattr(get_settings(), "apk_max_upload_mb", 1)
    chunks = (b"x"*65536 for _ in range(17))
    assert client.put(ADMIN+f"/releases/{row['id']}/apk?expected_revision=1",
                      headers={**setup,"Content-Type":"application/octet-stream"},content=chunks).status_code == 413
    def invalid(_):
        raise HTTPException(422, "Android SDK rejected APK metadata or signature.")
    monkeypatch.setattr(apk,"inspect_apk",invalid)
    assert upload(client,setup,row).status_code == 422
    current = client.get(ADMIN+f"/releases/{row['id']}",headers=setup).json()
    assert current["signature_status"] == "unavailable" and current["revision"] == 1
    assert not list(Path(get_settings().apk_storage_dir).glob("*.apk"))


def test_sdk_subprocess_failure_and_output_limit():
    import sys
    for code in ("raise SystemExit(1)", "print('x'*1100000)"):
        with pytest.raises(HTTPException) as failure:
            apk.tool_output([sys.executable,"-c",code])
        assert failure.value.status_code == 422


def test_real_sdk_output_parser_and_bad_signature(tmp_path, monkeypatch):
    # The external tool boundary is simulated; real debug-APK verification is recorded separately.
    tools = tmp_path/"sdk"
    (tools/"lib").mkdir(parents=True)
    import os
    (tools/("aapt2.exe" if os.name == "nt" else "aapt2")).touch()
    (tools/"lib/apksigner.jar").touch()
    monkeypatch.setattr(get_settings(), "android_build_tools_dir", str(tools))
    monkeypatch.setattr(apk.shutil, "which", lambda _: "java")
    path = tmp_path/"test.apk"
    path.write_bytes(archive())
    outputs = iter(["package: name='org.smartfood.app' versionCode='10' versionName='1.0.0'\nminSdkVersion:'24'\napplication-debuggable",
                    f"Signer #1 certificate SHA-256 digest: {CERT}\n"])
    monkeypatch.setattr(apk,"tool_output",lambda _: next(outputs))
    metadata = apk.inspect_apk(path)
    assert metadata["is_debug"] and metadata["min_android_sdk"] == 24 and metadata["certificate_sha256"] == CERT
    def invalid(_):
        raise HTTPException(422,"Android SDK rejected APK metadata or signature.")
    monkeypatch.setattr(apk,"tool_output",invalid)
    with pytest.raises(HTTPException):
        apk.inspect_apk(path)


@pytest.mark.parametrize("changes", [{"is_debug":True}, {"certificate_sha256":"b"*64}])
def test_signature_alone_cannot_validate_production(client, setup, monkeypatch, changes):
    mock_inspection(monkeypatch, **changes)
    row = upload(client, setup, create_release(client,setup)).json()
    assert row["signature_status"] == "verified"
    assert action(client,setup,row,"validate").status_code == 409
    assert not client.get(PUBLIC+"/releases").json()["items"]


def test_release_lifecycle_public_filtering_integrity_and_audit(client, setup, monkeypatch, db_session):
    mock_inspection(monkeypatch)
    draft = create_release(client,setup)
    uploaded = upload(client,setup,draft).json()
    assert uploaded["revision"] == 2
    assert upload(client,setup,draft).status_code == 409
    assert client.get(PUBLIC+f"/releases/{draft['id']}/download").status_code == 404
    assert client.get(ADMIN+f"/releases/{draft['id']}/download",headers=setup).status_code == 200
    validated = action(client,setup,uploaded,"validate").json()
    assert validated["status"] == "validated"
    assert action(client,setup,validated,"publish").status_code == 409  # owner gate
    monkeypatch.setattr(get_settings(),"enable_public_apk_downloads",True)
    published = action(client,setup,validated,"publish").json()
    assert published["status"] == "published"
    assert client.get(PUBLIC+"/releases/latest").json()["status"] == "unavailable"
    recommended = action(client,setup,published,"recommend").json()
    public = client.get(PUBLIC+"/releases/latest").json()["release"]
    assert public["id"] == draft["id"] and "file_path" not in public and "created_by_admin_id" not in public
    assert client.get(public["download_url"]).content == archive()
    row = db_session.get(ApkRelease,UUID(draft["id"]))
    path = apk.stored_path(row)
    original = path.read_bytes()
    path.write_bytes(original[:-1]+b"!")
    assert client.get(public["download_url"]).status_code == 409
    path.write_bytes(original)
    archived = action(client,setup,recommended,"archive").json()
    assert archived["status"] == "archived" and not archived["is_recommended"]
    assert client.get(public["download_url"]).status_code == 404
    assert action(client,setup,archived,"publish").status_code == 409
    actions = list(db_session.scalars(select(AuditLog.action).where(AuditLog.resource_type=="apk_release")))
    assert actions == ["release.create","release.upload","release.validate","release.publish","release.recommend","release.archive"]
    path.unlink()
    assert client.get(ADMIN+f"/releases/{draft['id']}/download",headers=setup).status_code == 404


def test_storage_path_traversal_and_missing(client, setup, monkeypatch, db_session):
    mock_inspection(monkeypatch)
    uploaded = upload(client,setup,create_release(client,setup)).json()
    row = db_session.get(ApkRelease,UUID(uploaded["id"]))
    row.file_path = "../outside.apk"
    db_session.commit()
    assert client.get(ADMIN+f"/releases/{row.id}/download",headers=setup).status_code == 404


def cms_action(client, headers, row, action, **changes):
    return client.post(ADMIN+f"/content/{row['slug']}/actions",headers=headers,
                       json=dict(expected_revision=row["revision"], action=action, confirmation=True, **changes))


def test_cms_versions_sanitization_public_snapshot_rollback_and_audit(client, setup, db_session):
    response = client.post(ADMIN+"/content",headers=setup,json={**CONTENT,"body":"<script>alert('bad')</script><b>Safe</b> &lt;img onerror=bad&gt;"})
    assert response.status_code == 201
    row = response.json()
    assert "<" not in row["body"] and "alert" not in row["body"]
    assert client.get(PUBLIC+"/content/test-about").status_code == 404
    assert client.get(PUBLIC+"/content").json()["items"] == []
    assert client.post(ADMIN+"/content",headers=setup,json=CONTENT).status_code == 409
    pub = cms_action(client,setup,row,"publish").json()
    assert client.get(PUBLIC+"/content/test-about").json()["body"] == row["body"]
    edited = client.patch(ADMIN+"/content/test-about",headers=setup,json=dict(expected_revision=pub["revision"],title="Draft title",body="Private draft")).json()
    assert edited["status"] == "draft"
    assert client.get(PUBLIC+"/content/test-about").json()["title"] == "About"
    assert client.get(ADMIN+"/analytics",headers=setup).json()["content"] == {"published":1}
    assert cms_action(client,setup,pub,"publish").status_code == 409
    rollback = cms_action(client,setup,edited,"rollback",version=1).json()
    assert rollback["body"] == row["body"] and rollback["revision"] > edited["revision"]
    assert cms_action(client,setup,rollback,"unpublish").status_code == 200
    assert client.get(PUBLIC+"/content/test-about").status_code == 404
    versions = list(db_session.scalars(select(ContentRevision).where(ContentRevision.slug==row["slug"])))
    assert len(versions) == 5
    audit = client.get(ADMIN+"/content/test-about",headers=setup).json()["history"]
    assert len(audit) == 5
    versions[0].body = "tampered"
    with pytest.raises(ValueError,match="immutable"):
        db_session.flush()
    db_session.rollback()


@pytest.mark.parametrize("kind", ["privacy","terms"])
def test_legal_publication_requires_review(client,setup,kind):
    row = client.post(ADMIN+"/content",headers=setup,json={**CONTENT,"kind":kind}).json()
    assert cms_action(client,setup,row,"publish").status_code == 422
    reviewed = cms_action(client,setup,row,"publish",review_reference="Synthetic review approval TEST-123")
    assert reviewed.status_code == 200
    assert client.get(PUBLIC+f"/content?kind={kind}").json()["items"][0]["kind"] == kind


def test_faq_publication_and_analytics(client,setup,monkeypatch):
    assert client.get(ADMIN+"/analytics",headers=setup).json()["total"] == 0
    row = client.post(ADMIN+"/content",headers=setup,json={**CONTENT,"kind":"faq","title":"What is SmartFood?"}).json()
    assert client.get(PUBLIC+"/faqs").json()["items"] == []
    cms_action(client,setup,row,"publish")
    assert len(client.get(PUBLIC+"/faqs").json()["items"]) == 1
    assert client.get(PUBLIC+"/faqs?locale=kn").json()["items"] == []
    mock_inspection(monkeypatch)
    row = upload(client,setup,create_release(client,setup)).json()
    metrics = client.get(ADMIN+"/analytics",headers=setup).json()
    assert metrics["total"] == 1 and metrics["status"]["draft"] == 1
    assert metrics["validation"] == {"verified":1} and metrics["faq"] == {"published":1}
    assert metrics["file_sizes"] == {"1.0.0":row["file_size_bytes"]}
    assert sum(metrics["history"].values()) == 1 and metrics["downloads"] is None
