"""Extract regulatory metadata (FSSAI, net quantity, manufacturing/expiry dates, barcode) from label text."""

from datetime import date, datetime
import re
from typing import Any

_MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def _parse_date_token(text: str) -> date | None:
    # 1. DD Month YYYY or compact DDMMMYYYY (e.g. "12 March 2022", "11SEP2022", "11-SEP-2022")
    m_named = re.search(
        r"\b(\d{1,2})[\s\-/]*([A-Za-z]{3,9})[,\s\-/]*(\d{2,4})\b",
        text,
    )
    if m_named:
        day = int(m_named.group(1))
        month = _MONTH_MAP.get(m_named.group(2).lower())
        year = int(m_named.group(3))
        if year < 100:
            year += 2000
        if month and 1 <= day <= 31:
            try:
                return date(year, month, day)
            except ValueError:
                pass

    # 2. YYYY-MM-DD or YYYY/MM/DD
    m_iso = re.search(r"\b(20\d{2})[/.\-](\d{1,2})[/.\-](\d{1,2})\b", text)
    if m_iso:
        try:
            return date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        except ValueError:
            pass

    # 3. DD/MM/YYYY or DD-MM-YYYY or DD.MM.YYYY
    m_num = re.search(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})\b", text)
    if m_num:
        day = int(m_num.group(1))
        month = int(m_num.group(2))
        year = int(m_num.group(3))
        if year < 100:
            year += 2000
        try:
            return date(year, month, day)
        except ValueError:
            pass

    return None


def _add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    days_in_month = [31, 29 if y % 4 == 0 and (y % 100 != 0 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return date(y, m, min(d.day, days_in_month[m - 1]))


def _looks_like_ambiguous_date(snippet: str) -> bool:
    cleaned = snippet.strip()
    if not cleaned:
        return False
    # Reject regulatory/unrelated text (e.g. FSSAI licence numbers, product names, URLs)
    if re.search(r"(?:fssai|lic(?:ence|ense)?|www\.|http|ice\s*cream|\b\d{8,}\b)", cleaned, flags=re.IGNORECASE):
        return False
    # Require a plausible date-like pattern (e.g. DD/MM, DDMMM, 20XX)
    return bool(
        re.search(r"\b\d{1,2}[/\-.]\d{1,2}", cleaned)
        or re.search(r"\b\d{1,2}[\s\-/]*[A-Za-z]{3,9}", cleaned)
        or re.search(r"\b20\d{2}\b", cleaned)
    )


def extract_label_metadata(text: str, *, reference_today: date | None = None) -> dict[str, Any]:
    """Extract FSSAI licence, net quantity, manufacturing/expiry dates, and expiry status from OCR/label text."""
    raw = text or ""
    today = reference_today or datetime.now().date()

    # FSSAI 14-digit licence number
    fssai: str | None = None
    m_fssai = re.search(
        r"(?:fssai|fssl|lic(?:ence|ense)?\.?\s*(?:no\.?)?)[^0-9]{0,20}(\d{14})\b",
        raw,
        flags=re.IGNORECASE,
    )
    if m_fssai:
        fssai = m_fssai.group(1)

    # Barcode (EAN-13 / UPC-12, excluding FSSAI)
    barcode_detected: str | None = None
    for m_bc in re.finditer(r"\b(\d{12,13})\b", raw):
        candidate = m_bc.group(1)
        if candidate != fssai:
            barcode_detected = candidate
            break

    # Net quantity: never reuse basis headers like "per 100 ml" or "100 ml / 53 g"
    qty_scan_text = re.sub(
        r"(?:per\s*)?100\s*(?:ml|g)\s*(?:/\s*\d+(?:\.\d+)?\s*(?:g|ml))?",
        " ",
        raw,
        flags=re.IGNORECASE,
    )
    net_quantity: str | None = None
    m_explicit_qty = re.search(
        r"net\s*(?:qty|quantity|wt|weight|vol|volume)\.?\s*[:\-]?\s*(\d+(?:\.\d+)?\s*(?:L|l|ml|mL|g|kg))\b",
        qty_scan_text,
        flags=re.IGNORECASE,
    )
    if m_explicit_qty:
        net_quantity = m_explicit_qty.group(1)
    else:
        # Without explicit "Net Qty" label, only accept L/kg or standalone ml/g not preceded by nutrition keywords
        m_qty = re.search(r"\b(\d+(?:\.\d+)?)\s*(L|kg)\b", qty_scan_text)
        if m_qty:
            net_quantity = f"{m_qty.group(1)} {m_qty.group(2)}"

    # Manufacturing date (strict word boundaries to avoid matching inside unrelated words)
    mfg_date: date | None = None
    m_mfg = re.search(
        r"\b(?:mfg\.?|manufactured|pkd\.?|packed(?:\s+on)?|date\s+of\s+mfg\.?)\b\s*[:\-]?\s*([^\n]{0,35}(?:\n[^\n]{0,25})?)",
        raw,
        flags=re.IGNORECASE,
    )
    if m_mfg:
        mfg_date = _parse_date_token(m_mfg.group(1))

    # Expiry / Best Before date (strict word boundaries; reject unrelated regulatory/product text)
    expiry_date: date | None = None
    expiry_raw: str | None = None
    expiry_date_ambiguous = False
    m_exp = re.search(
        r"\b(?:exp\.?|expiry(?:\s+date)?|use\s+by|best\s+before|b\.?\s*b\.?)\b\s*[:\-]?\s*([^\n]{0,40}(?:\n[^\n]{0,25})?)",
        raw,
        flags=re.IGNORECASE,
    )
    if m_exp:
        exp_block = m_exp.group(1).strip()
        exp_first_line = exp_block.splitlines()[0].strip() if exp_block else ""
        expiry_date = _parse_date_token(exp_block)
        if expiry_date is not None:
            expiry_raw = exp_first_line or exp_block
        else:
            if mfg_date is not None:
                m_rel = re.search(r"(\d+)\s*(months?|days?)", exp_block, flags=re.IGNORECASE)
                if m_rel:
                    count = int(m_rel.group(1))
                    unit = m_rel.group(2).lower()
                    if unit.startswith("month"):
                        expiry_date = _add_months(mfg_date, count)
                        expiry_raw = exp_first_line or exp_block
            if expiry_date is None and _looks_like_ambiguous_date(exp_first_line):
                expiry_date_ambiguous = True
                expiry_raw = exp_first_line

    is_expired: bool | None = None
    if expiry_date is not None:
        is_expired = expiry_date < today

    return {
        "fssai_license": fssai,
        "barcode_detected": barcode_detected,
        "net_quantity": net_quantity,
        "mfg_date": mfg_date.isoformat() if mfg_date else None,
        "expiry_date": expiry_date.isoformat() if expiry_date else None,
        "expiry_raw": expiry_raw,
        "expiry_date_ambiguous": expiry_date_ambiguous,
        "is_expired": is_expired,
    }
