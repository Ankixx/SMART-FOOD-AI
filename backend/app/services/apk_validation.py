"""Bounded APK inspection. Uploaded archives are never extracted or executed."""
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import struct
import subprocess
import tempfile
import time
import zipfile
import zlib

from fastapi import HTTPException
from app.core.config import get_settings


def checksum(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect_archive(path):
    try:
        # Bound the central directory before ZipFile allocates its entry objects.
        with Path(path).open("rb") as stream:
            if stream.read(4) != b"PK\x03\x04":
                raise ValueError()
            stream.seek(max(0, Path(path).stat().st_size - 65557))
            tail = stream.read()
        end = tail.rfind(b"PK\x05\x06")
        if end < 0 or len(tail) - end < 22:
            raise ValueError()
        _, disk, start_disk, disk_entries, entries, directory_size, _, comment = struct.unpack_from("<4s4H2LH", tail, end)
        if disk or start_disk or disk_entries != entries or not 1 <= entries <= 10000 or directory_size > 8*1024*1024 or end+22+comment != len(tail):
            raise ValueError()
        with zipfile.ZipFile(path) as archive:
            names = set()
            total = 0
            for entry in archive.infolist():
                name = entry.filename
                parts = PurePosixPath(name).parts
                if (name in names or "\\" in entry.orig_filename or ":" in name or name.startswith("/")
                    or ".." in parts or "\x00" in entry.orig_filename or not parts
                    or stat.S_ISLNK(entry.external_attr >> 16) or entry.flag_bits & 1
                    or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    raise ValueError()
                names.add(name)
                total += entry.file_size
                if total > 768*1024*1024 or entry.file_size > 300*1024*1024 or entry.file_size > max(1, entry.compress_size)*200:
                    raise ValueError()
            if "AndroidManifest.xml" not in names or "classes.dex" not in names:
                raise ValueError()
            # Read each entry in chunks to verify CRCs and archive integrity.
            for entry in archive.infolist():
                with archive.open(entry) as stream:
                    while stream.read(1024*1024):
                        pass
    except (ValueError, OSError, zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError):
        raise HTTPException(422, "Malformed or unsafe APK archive.") from None


def tool_output(args):
    """Fixed commands, no shell; cap time, output size and Java heap."""
    try:
        with tempfile.TemporaryFile() as output:
            proc = subprocess.Popen(args, stdout=output, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, shell=False,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                deadline = time.monotonic() + 45
                while proc.poll() is None:
                    if time.monotonic() > deadline or os.fstat(output.fileno()).st_size > 1024*1024:
                        raise HTTPException(422, "APK inspection exceeded resource limits.")
                    time.sleep(0.05)
                if os.fstat(output.fileno()).st_size > 1024*1024:
                    raise HTTPException(422, "APK inspection exceeded resource limits.")
                output.seek(0)
                result = output.read(1024*1024).decode("utf-8", errors="replace").replace("\r\n", "\n")
                if proc.returncode:
                    raise HTTPException(422, "Android SDK rejected APK metadata or signature.")
                return result
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
    except OSError:
        raise HTTPException(503, "APK verification tools unavailable; publication blocked.") from None


def inspect_apk(path):
    inspect_archive(path)
    settings = get_settings()
    directory = Path(settings.android_build_tools_dir)
    aapt = directory / ("aapt2.exe" if os.name == "nt" else "aapt2")
    signer = directory / "lib" / "apksigner.jar"
    java = shutil.which("java")
    if not settings.android_build_tools_dir or not aapt.is_file() or not signer.is_file() or not java:
        raise HTTPException(503, "APK verification tools unavailable; publication blocked.")
    metadata = tool_output([str(aapt), "dump", "badging", str(path)])
    signature = tool_output([java, "-Xmx256m", "-jar", str(signer), "verify", "--verbose", "--print-certs", str(path)])
    package = re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", metadata, re.M)
    sdk = re.search(r"^(?:sdkVersion|minSdkVersion):'(\d+)'", metadata, re.M)
    certs = re.findall(r"^Signer #\d+ certificate SHA-256 digest: ([a-fA-F0-9]{64})$", signature, re.M)
    if not package or not sdk or len(certs) != 1:
        raise HTTPException(422, "Required APK metadata or single signing certificate unavailable.")
    return dict(package_name=package[1], version_code=int(package[2]), version_name=package[3],
                min_android_sdk=int(sdk[1]), certificate_sha256=certs[0].lower(),
                is_debug="application-debuggable" in metadata or "android debug" in signature.lower(),
                sha256_checksum=checksum(path), file_size_bytes=Path(path).stat().st_size,
                signature_status="verified")


def policy_error(release):
    settings = get_settings()
    if not settings.apk_approved_package or release.package_name != settings.apk_approved_package:
        return "Approved production package identity is not configured or does not match."
    approved = settings.apk_approved_cert_sha256.lower().replace(":", "")
    if not re.fullmatch(r"[a-f0-9]{64}", approved) or release.certificate_sha256 != approved:
        return "Approved production signing certificate is not configured or does not match."
    if release.is_debug is not False:
        return "Debug or unknown builds cannot be published."
    if release.signature_status != "verified" or not release.is_verified:
        return "APK verification is required."
    return None


def stored_path(release):
    root = Path(get_settings().apk_storage_dir).resolve()
    path = (root / (release.file_path or "missing")).resolve()
    if path.parent != root or not path.is_file() or path.is_symlink():
        raise HTTPException(404, "APK file unavailable.")
    return path


def verified_file(release):
    path = stored_path(release)
    if path.stat().st_size != release.file_size_bytes or checksum(path) != release.sha256_checksum:
        raise HTTPException(409, "APK integrity check failed; download unavailable.")
    return path
