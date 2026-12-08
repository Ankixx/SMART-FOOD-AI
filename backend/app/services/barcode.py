"""Barcode format and GS1 modulo-10 checksum validation for food products."""

from dataclasses import dataclass
import re


@dataclass
class BarcodeValidationResult:
    is_valid: bool
    raw_input: str
    normalized_code: str | None
    barcode_format: str | None
    error_reason: str | None = None


def _gs1_check_digit(digits_without_check: str) -> int:
    """Compute GS1 modulo-10 check digit from right-to-left alternating weights 3 and 1."""
    total = 0
    for idx, ch in enumerate(reversed(digits_without_check)):
        weight = 3 if idx % 2 == 0 else 1
        total += int(ch) * weight
    return (10 - (total % 10)) % 10


def _expand_upce_to_upca(upce: str) -> str | None:
    """Expand an 8-digit UPC-E barcode (number system 0 or 1 + 6 body + 1 check) to 12-digit UPC-A."""
    if len(upce) != 8 or upce[0] not in ("0", "1"):
        return None
    ns = upce[0]
    d1, d2, d3, d4, d5, d6 = upce[1], upce[2], upce[3], upce[4], upce[5], upce[6]
    check = upce[7]
    if d6 in ("0", "1", "2"):
        body = f"{ns}{d1}{d2}{d6}0000{d3}{d4}{d5}"
    elif d6 == "3":
        body = f"{ns}{d1}{d2}{d3}00000{d4}{d5}"
    elif d6 == "4":
        body = f"{ns}{d1}{d2}{d3}{d4}00000{d5}"
    else:
        body = f"{ns}{d1}{d2}{d3}{d4}{d5}0000{d6}"
    return f"{body}{check}"


def validate_barcode(raw_barcode: str) -> BarcodeValidationResult:
    """Validate EAN-8, UPC-A, UPC-E, EAN-13, or GTIN-14 barcode format and checksum."""
    cleaned = re.sub(r"[\s\-]", "", (raw_barcode or "").strip())
    if not cleaned:
        return BarcodeValidationResult(
            is_valid=False,
            raw_input=raw_barcode,
            normalized_code=None,
            barcode_format=None,
            error_reason="Barcode cannot be empty.",
        )
    if not cleaned.isdigit():
        return BarcodeValidationResult(
            is_valid=False,
            raw_input=raw_barcode,
            normalized_code=None,
            barcode_format=None,
            error_reason="Barcode must contain digits only.",
        )

    length = len(cleaned)
    if length == 8:
        # Check EAN-8 first; if invalid EAN-8 checksum and starts with 0/1, check UPC-E
        expected_ean8 = _gs1_check_digit(cleaned[:-1])
        if int(cleaned[-1]) == expected_ean8:
            return BarcodeValidationResult(
                is_valid=True,
                raw_input=raw_barcode,
                normalized_code=cleaned,
                barcode_format="EAN-8",
            )
        expanded = _expand_upce_to_upca(cleaned)
        if expanded and int(expanded[-1]) == _gs1_check_digit(expanded[:-1]):
            return BarcodeValidationResult(
                is_valid=True,
                raw_input=raw_barcode,
                normalized_code=cleaned,
                barcode_format="UPC-E",
            )
        return BarcodeValidationResult(
            is_valid=False,
            raw_input=raw_barcode,
            normalized_code=None,
            barcode_format="EAN-8/UPC-E",
            error_reason="Invalid 8-digit barcode checksum.",
        )

    format_map = {12: "UPC-A", 13: "EAN-13", 14: "GTIN-14"}
    if length not in format_map:
        return BarcodeValidationResult(
            is_valid=False,
            raw_input=raw_barcode,
            normalized_code=None,
            barcode_format=None,
            error_reason=f"Unsupported barcode length ({length}). Expected 8, 12, 13, or 14 digits.",
        )

    expected_check = _gs1_check_digit(cleaned[:-1])
    if int(cleaned[-1]) != expected_check:
        return BarcodeValidationResult(
            is_valid=False,
            raw_input=raw_barcode,
            normalized_code=None,
            barcode_format=format_map[length],
            error_reason=f"Invalid {format_map[length]} check digit (expected {expected_check}, got {cleaned[-1]}).",
        )

    return BarcodeValidationResult(
        is_valid=True,
        raw_input=raw_barcode,
        normalized_code=cleaned,
        barcode_format=format_map[length],
    )
