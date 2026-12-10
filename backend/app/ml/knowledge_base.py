"""Ingredient, INS/E-number additive, allergen, and dietary screening engine."""

from dataclasses import dataclass, field
from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Any

KB_PATH = Path(__file__).resolve().parents[1] / "data" / "knowledge_base.json"

_PRECAUTIONARY_PATTERNS = [
    r"may contain(?:\s+traces\s+of)?\s*[:\-]?\s*([^\.\n;]+)",
    r"manufactured in a facility that (?:also )?(?:processes|handles)\s*([^\.\n;]+)",
    r"processed on (?:shared )?equipment (?:that also handles|with)\s*([^\.\n;]+)",
    r"traces of\s+([^\.\n;]+)",
]

_EXPLICIT_ALLERGEN_PATTERNS = [
    r"allergen(?:s| advice| information)?\s*[:\-]\s*([^\.\n]+)",
    r"(?<!may )contains\s*[:\-]\s*([^\.\n]+)",
]


@dataclass
class KBAnalysisResult:
    ingredients_extracted: list[str] = field(default_factory=list)
    matched_ingredients: list[dict[str, Any]] = field(default_factory=list)
    additives_detected: list[dict[str, Any]] = field(default_factory=list)
    explicit_allergens: list[dict[str, Any]] = field(default_factory=list)
    precautionary_allergens: list[dict[str, Any]] = field(default_factory=list)
    dietary_screening: dict[str, Any] = field(default_factory=dict)


@lru_cache
def load_knowledge_base() -> dict[str, Any]:
    with KB_PATH.open("r", encoding="utf-8") as fh:
        kb = json.load(fh)
    override_path = KB_PATH.parent / "admin_kb_overrides.json"
    if override_path.exists():
        try:
            with override_path.open("r", encoding="utf-8") as fh:
                overrides = json.load(fh)
            for section in ("ingredients", "additives", "allergens"):
                baseline = {item.get("canonical_name") or item.get("code"): item for item in kb.get(section, [])}
                for item in overrides.get(section, []):
                    key = item.get("canonical_name") or item.get("code")
                    if key:
                        baseline[key] = item
                kb[section] = list(baseline.values())
        except (json.JSONDecodeError, OSError):
            # Corrupt or temporarily unreadable administrator data must not disable the validated baseline.
            return kb
    return kb


_NOISE_INGREDIENT_RE = re.compile(
    r"(?:https?://|www\.|\.(?:com|in|org|net)\b|@|\b\d{8,}\b|fssai|lic\.?\s*no)",
    re.IGNORECASE,
)


def extract_ingredient_list(raw_text: str, *, require_header: bool = False) -> list[str]:
    """Extract clean ingredient tokens from an OCR or label ingredients block."""
    if not raw_text:
        return []

    text = raw_text
    # Isolate segment after 'Ingredients:' if present
    match = re.search(r"ingredients?\s*[:\-]\s*(.+)", text, flags=re.IGNORECASE | re.DOTALL)
    if match:
        text = match.group(1)
    elif require_header:
        return []

    # Stop before allergen/nutrition/storage/regulatory/website footer sections
    stop_match = re.search(
        r"\b(allergen|may contain|nutrition(?:al)?\s+(?:facts|information)|storage|best before|manufactured by|marketed by|packed by|fssai|lic\.?\s*no|net\s*(?:qty|wt|vol)|customer\s+care|mfg\.?|exp\.?)\b|https?://|www\.",
        text,
        flags=re.IGNORECASE,
    )
    if stop_match:
        text = text[: stop_match.start()]

    # Split on commas/semicolons outside parentheses
    tokens: list[str] = []
    current: list[str] = []
    depth = 0
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]" and depth > 0:
            depth -= 1
        if ch in ",;" and depth == 0:
            item = "".join(current).strip(" .\n\t")
            if item:
                tokens.append(re.sub(r"\s+", " ", item))
            current = []
        else:
            current.append(ch)
    tail = "".join(current).strip(" .\n\t")
    if tail:
        tokens.append(re.sub(r"\s+", " ", tail))
    return [t for t in tokens if len(t) >= 2 and not _NOISE_INGREDIENT_RE.search(t)]


def _normalize_code(raw_code: str) -> str:
    cleaned = re.sub(r"\s+", "", raw_code.upper())
    cleaned = re.sub(r"^(INS|E)", "", cleaned)
    # Normalize bracketed sub-codes e.g. 500(II) -> 500ii or 500
    cleaned = cleaned.replace("(", "").replace(")", "")
    return cleaned


def _extract_bracket_blocks(text: str) -> list[str]:
    """Extract top-level (...) and [...] contents, preserving nested brackets."""
    blocks: list[str] = []
    stack: list[int] = []
    for idx, ch in enumerate(text):
        if ch in "([":
            stack.append(idx)
        elif ch in ")]" and stack:
            start = stack.pop()
            if not stack:
                blocks.append(text[start + 1 : idx])
    return blocks


def _ocr_skeleton(text: str) -> str:
    """Normalize common OCR confusables (l/1/i -> i, 0 -> o) for tolerant matching."""
    return text.lower().translate(str.maketrans({"l": "i", "1": "i", "0": "o"}))


def _term_in_text(term: str, lower_text: str, skeleton_text: str) -> tuple[bool, bool]:
    """Return (matched, was_ocr_normalized)."""
    term_lower = term.lower()
    if re.search(rf"\b{re.escape(term_lower)}\b", lower_text):
        return True, False
    if len(term_lower) >= 4:
        skel_term = _ocr_skeleton(term_lower)
        if re.search(rf"\b{re.escape(skel_term)}\b", skeleton_text):
            return True, True
    return False, False


def detect_additives(text: str) -> list[dict[str, Any]]:
    """Recognize INS numbers, E-numbers, bracketed codes, and named additives."""
    if not text:
        return []

    kb = load_knowledge_base()
    lower_text = text.lower()
    detected: dict[str, dict[str, Any]] = {}

    # 1. Explicit INS / E-number code scan (e.g. INS 322, E322, INS 500(ii), (322), [E471])
    code_hits: set[str] = set()
    for match in re.finditer(
        r"\b(?:INS|E)\s*[-]?\s*(\d{3,4}[a-z]?(?:\([ivx]+\))?)",
        text,
        flags=re.IGNORECASE,
    ):
        code_hits.add(_normalize_code(match.group(1)))

    # Bracketed codes following functional descriptors e.g. "Emulsifier (322, 471)" or "Raising Agents [500(ii), 503(ii)]"
    for inner in _extract_bracket_blocks(text):
        if len(inner) > 120:
            continue
        for num in re.finditer(r"\b(\d{3,4}[a-z]?(?:\([ivx]+\))?)\b", inner, flags=re.IGNORECASE):
            code_hits.add(_normalize_code(num.group(1)))

    for additive in kb["additives"]:
        base_num = _normalize_code(additive["code"])
        base_digits = re.match(r"(\d{3,4})", base_num)
        matched_via: list[str] = []

        if base_num.lower() in {c.lower() for c in code_hits} or (
            base_digits and base_digits.group(1) in code_hits and not re.search(r"[a-z]$", base_num.lower())
        ):
            matched_via.append(f"code:{additive['code']}")

        for alias in additive.get("aliases", []):
            if alias.isdigit():
                continue
            if re.search(rf"\b{re.escape(alias.lower())}\b", lower_text):
                matched_via.append(f"name:{alias}")

        if matched_via:
            detected[additive["code"]] = {
                "code": additive["code"],
                "e_code": additive.get("e_code"),
                "name": additive["name"],
                "functional_class": additive["functional_class"],
                "purpose_explanation": additive["purpose_explanation"],
                "is_vegan": additive.get("is_vegan"),
                "is_vegetarian": additive.get("is_vegetarian"),
                "matched_via": sorted(set(matched_via)),
            }

    return list(detected.values())


def detect_allergens(text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Detect and deduplicate explicit allergens vs precautionary cross-contact warnings."""
    if not text:
        return [], []

    kb = load_knowledge_base()
    lower_text = text.lower()

    precautionary_segments: list[str] = []
    for pat in _PRECAUTIONARY_PATTERNS:
        for m in re.finditer(pat, lower_text, flags=re.IGNORECASE):
            precautionary_segments.append(m.group(1))
    precautionary_blob = " ; ".join(precautionary_segments)

    # Remove precautionary sentences before scanning for direct ingredient/explicit allergen presence
    direct_text = lower_text
    for pat in _PRECAUTIONARY_PATTERNS:
        direct_text = re.sub(pat, " ", direct_text, flags=re.IGNORECASE)

    explicit_segments: list[str] = []
    for pat in _EXPLICIT_ALLERGEN_PATTERNS:
        for m in re.finditer(pat, direct_text, flags=re.IGNORECASE):
            explicit_segments.append(m.group(1))
    explicit_blob = " ; ".join(explicit_segments)

    explicit_map: dict[str, dict[str, Any]] = {}
    precautionary_map: dict[str, dict[str, Any]] = {}
    direct_skeleton = _ocr_skeleton(direct_text)
    explicit_skeleton = _ocr_skeleton(explicit_blob)
    precautionary_skeleton = _ocr_skeleton(precautionary_blob)

    for allergen in kb["allergens"]:
        code = allergen["code"]
        direct_triggers: list[str] = []
        declared_triggers: list[str] = []
        precautionary_triggers: list[str] = []

        for syn in allergen["synonyms"]:
            m_direct, norm_direct = _term_in_text(syn, direct_text, direct_skeleton)
            if m_direct:
                direct_triggers.append(f"{syn} (ocr-normalized)" if norm_direct else syn)
            if explicit_blob:
                m_exp, norm_exp = _term_in_text(syn, explicit_blob, explicit_skeleton)
                if m_exp:
                    declared_triggers.append(f"{syn} (ocr-normalized)" if norm_exp else syn)
            if precautionary_blob:
                m_pre, norm_pre = _term_in_text(syn, precautionary_blob, precautionary_skeleton)
                if m_pre:
                    precautionary_triggers.append(f"{syn} (ocr-normalized)" if norm_pre else syn)

        if direct_triggers or declared_triggers:
            explicit_map[code] = {
                "code": code,
                "name": allergen["name"],
                "declaration_type": "explicit",
                "matched_terms": sorted(set(direct_triggers + declared_triggers)),
                "severity_notes": allergen.get("severity_notes"),
            }
        elif precautionary_triggers:
            precautionary_map[code] = {
                "code": code,
                "name": allergen["name"],
                "declaration_type": "precautionary_may_contain",
                "matched_terms": sorted(set(precautionary_triggers)),
                "severity_notes": allergen.get("severity_notes"),
            }

    return list(explicit_map.values()), list(precautionary_map.values())


def analyze_ingredients_and_allergens(
    raw_text: str,
    *,
    require_ingredients_header: bool = False,
) -> KBAnalysisResult:
    """Run full ingredient extraction, KB matching, additive detection, allergen deduplication, and veg screening."""
    kb = load_knowledge_base()
    lower_text = (raw_text or "").lower()
    extracted_tokens = extract_ingredient_list(raw_text or "", require_header=require_ingredients_header)
    additives = detect_additives(raw_text or "")
    explicit_allergens, precautionary_allergens = detect_allergens(raw_text or "")

    matched_ingredients: list[dict[str, Any]] = []
    seen_ing: set[str] = set()
    lower_skeleton = _ocr_skeleton(lower_text)
    for ing in kb["ingredients"]:
        hits: list[str] = []
        for alias in ing.get("aliases", []):
            matched, was_norm = _term_in_text(alias, lower_text, lower_skeleton)
            if matched:
                hits.append(f"{alias} (ocr-normalized)" if was_norm else alias)
        if hits and ing["canonical_name"] not in seen_ing:
            seen_ing.add(ing["canonical_name"])
            matched_ingredients.append(
                {
                    "canonical_name": ing["canonical_name"],
                    "category": ing.get("category"),
                    "is_vegan": ing.get("is_vegan"),
                    "is_vegetarian": ing.get("is_vegetarian"),
                    "description": ing.get("description"),
                    "matched_aliases": hits,
                }
            )

    # Vegetarian & Vegan Screening (honest, never falsely certifies if unknown)
    non_veg_reasons: list[str] = []
    non_vegan_reasons: list[str] = []
    uncertain_vegan_reasons: list[str] = []

    for item in matched_ingredients + additives:
        label = item.get("canonical_name") or item.get("name")
        if item.get("is_vegetarian") is False:
            non_veg_reasons.append(f"{label} is non-vegetarian.")
        if item.get("is_vegan") is False:
            non_vegan_reasons.append(f"{label} is not vegan.")
        elif item.get("is_vegan") is None:
            uncertain_vegan_reasons.append(f"{label} source (plant vs animal) is unspecified.")

    # Direct meat/seafood keyword fallback
    for animal_kw in ("chicken", "mutton", "beef", "pork", "meat", "gelatin", "lard", "tallow", "fish", "prawn", "shrimp"):
        if re.search(rf"\b{animal_kw}\b", lower_text):
            msg = f"Contains '{animal_kw}'."
            if msg not in non_veg_reasons:
                non_veg_reasons.append(msg)
            if msg not in non_vegan_reasons:
                non_vegan_reasons.append(msg)

    if non_veg_reasons:
        veg_status = "non_vegetarian"
    elif not raw_text or not extracted_tokens:
        veg_status = "unverified"
    else:
        veg_status = "likely_vegetarian"

    if non_vegan_reasons:
        vegan_status = "non_vegan"
    elif uncertain_vegan_reasons:
        vegan_status = "uncertain_source"
    elif not raw_text or not extracted_tokens:
        vegan_status = "unverified"
    else:
        vegan_status = "likely_vegan"

    return KBAnalysisResult(
        ingredients_extracted=extracted_tokens,
        matched_ingredients=matched_ingredients,
        additives_detected=additives,
        explicit_allergens=explicit_allergens,
        precautionary_allergens=precautionary_allergens,
        dietary_screening={
            "vegetarian_status": veg_status,
            "vegan_status": vegan_status,
            "non_vegetarian_reasons": non_veg_reasons,
            "non_vegan_reasons": non_vegan_reasons,
            "uncertain_source_notes": uncertain_vegan_reasons,
            "disclaimer": "Automated ingredient screening only; verify official packaging marks.",
        },
    )
