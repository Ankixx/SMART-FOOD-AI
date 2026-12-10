"""Nutrition facts extraction and honesty-preserving validation."""

from dataclasses import dataclass, field
import re
from typing import Any

CORE_NUTRIENT_SPECS: dict[str, tuple[str, list[str]]] = {
    "energy_kcal": ("kcal", [r"energy(?:\s*\(kcal\))?", r"calories"]),
    "protein_g": ("g", [r"proteins?"]),
    "carbs_g": ("g", [r"total\s+carbohydrates?", r"carbohydrates?", r"carbs"]),
    "added_sugars_g": ("g", [r"of\s+which\s+added\s+sugars?", r"added\s+sugars?"]),
    "total_sugars_g": ("g", [r"total\s+sugars?", r"of\s+which\s+sugars?", r"(?<!added\s)sugars?"]),
    "saturated_fat_g": ("g", [r"saturated\s+fat(?:ty\s+acids)?", r"saturates"]),
    "trans_fat_g": ("g", [r"trans\s+fat(?:ty\s+acids)?"]),
    "total_fat_g": ("g", [r"total\s+fat", r"(?<!saturated\s)(?<!trans\s)fats?"]),
    "fibre_g": ("g", [r"dietary\s+fib(?:re|er)", r"fib(?:re|er)"]),
    "cholesterol_mg": ("mg", [r"cholesterol"]),
    "sodium_mg": ("mg", [r"sodium"]),
    "salt_g": ("g", [r"salt"]),
}

_MAX_PLAUSIBLE_PER_100 = {
    "energy_kcal": 950.0,
    "protein_g": 100.0,
    "carbs_g": 100.0,
    "total_sugars_g": 100.0,
    "added_sugars_g": 100.0,
    "total_fat_g": 100.0,
    "saturated_fat_g": 100.0,
    "trans_fat_g": 100.0,
    "fibre_g": 100.0,
    "cholesterol_mg": 5000.0,
    "sodium_mg": 40000.0,
    "salt_g": 100.0,
}


@dataclass
class NutrientMeasurement:
    key: str
    value: float | None
    unit: str
    basis: str
    status: str  # unavailable | verified | provisional_ocr | calculated
    source: str
    confidence: float | None = None
    warning: str | None = None


@dataclass
class NutritionParseResult:
    basis_detected: str
    serving_size_g: float | None
    equivalent_basis: str | None = None
    nutrients: dict[str, NutrientMeasurement] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    completeness_ratio: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "basis_detected": self.basis_detected,
            "equivalent_basis": self.equivalent_basis,
            "serving_size_g": self.serving_size_g,
            "completeness_ratio": self.completeness_ratio,
            "warnings": self.warnings,
            "nutrients": {
                k: {
                    "value": m.value,
                    "unit": m.unit,
                    "basis": m.basis,
                    "status": m.status,
                    "source": m.source,
                    "confidence": m.confidence,
                    "warning": m.warning,
                }
                for k, m in self.nutrients.items()
            },
        }


def _detect_basis_and_serving(text: str) -> tuple[str, float | None, str | None]:
    lower = text.lower()
    serving_g: float | None = None
    serving_match = re.search(
        r"serving\s+size\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(g|ml)\b", lower
    )
    if serving_match:
        serving_g = float(serving_match.group(1))

    # Dual equivalent volume/mass basis e.g. "100 ml / 53 g" or "per 100 ml (53 g)"
    dual_match = re.search(
        r"(?:per\s*)?100\s*(ml|g)\s*(?:/|\(|approx\.?)\s*(\d+(?:\.\d+)?)\s*(g|ml)\)?",
        lower,
    )
    if dual_match:
        u1, v2, u2 = dual_match.group(1), dual_match.group(2), dual_match.group(3)
        basis = "per_100ml" if u1 == "ml" else "per_100g"
        eq_basis = f"100 {u1} / {v2} {u2}"
        return basis, serving_g, eq_basis

    if re.search(r"(?:per\s*)?100\s*ml\b", lower):
        return "per_100ml", serving_g, None
    if re.search(r"(?:per\s*)?100\s*g\b", lower):
        return "per_100g", serving_g, None
    if re.search(r"per\s+serving\b", lower):
        return "per_serving", serving_g, None
    return "per_100g", serving_g, None


def _normalize_value(
    key: str,
    raw_val: float,
    raw_unit: str,
    expected_unit: str,
    basis: str,
    base_status: str,
    source: str,
    confidence: float | None,
) -> NutrientMeasurement:
    unit = raw_unit.lower().strip()
    val = raw_val
    status = base_status
    warning: str | None = None

    if key == "energy_kcal":
        if unit == "kj":
            val = round(raw_val / 4.184, 2)
            unit = "kcal"
            status = "calculated"
            warning = f"Converted from {raw_val} kJ to kcal (factor 4.184)."
        elif unit in ("", "kcal"):
            unit = "kcal"
        else:
            return NutrientMeasurement(
                key=key,
                value=None,
                unit=expected_unit,
                basis=basis,
                status="unavailable",
                source=source,
                confidence=confidence,
                warning=f"Unrecognized energy unit '{raw_unit}'; value not converted.",
            )
    elif expected_unit == "g":
        if unit == "mg":
            val = round(raw_val / 1000.0, 4)
            unit = "g"
            status = "calculated"
        elif unit in ("", "g"):
            unit = "g"
        else:
            return NutrientMeasurement(
                key=key,
                value=None,
                unit=expected_unit,
                basis=basis,
                status="unavailable",
                source=source,
                confidence=confidence,
                warning=f"Corrupted unit '{raw_unit}' for {key}; preserved as unavailable.",
            )
    elif expected_unit == "mg":
        if unit == "g":
            val = round(raw_val * 1000.0, 2)
            unit = "mg"
            status = "calculated"
        elif unit in ("", "mg"):
            unit = "mg"
        else:
            return NutrientMeasurement(
                key=key,
                value=None,
                unit=expected_unit,
                basis=basis,
                status="unavailable",
                source=source,
                confidence=confidence,
                warning=f"Corrupted unit '{raw_unit}' for {key}; preserved as unavailable.",
            )

    if val < 0:
        return NutrientMeasurement(
            key=key,
            value=None,
            unit=expected_unit,
            basis=basis,
            status="unavailable",
            source=source,
            confidence=confidence,
            warning=f"Negative value ({val}) rejected.",
        )

    if basis in ("per_100g", "per_100ml"):
        max_allowed = _MAX_PLAUSIBLE_PER_100.get(key)
        if max_allowed is not None and val > max_allowed:
            return NutrientMeasurement(
                key=key,
                value=None,
                unit=expected_unit,
                basis=basis,
                status="unavailable",
                source=source,
                confidence=confidence,
                warning=f"Implausible {basis} value ({val} {unit} > {max_allowed}); flagged instead of silently keeping corrupted OCR.",
            )

    return NutrientMeasurement(
        key=key,
        value=round(val, 3),
        unit=unit,
        basis=basis,
        status=status,
        source=source,
        confidence=confidence,
        warning=warning,
    )


def parse_nutrition_text(
    raw_text: str,
    source: str = "ocr",
    default_status: str = "provisional_ocr",
    confidence: float | None = None,
) -> NutritionParseResult:
    """Parse structured nutrition values from label text without ever inventing missing nutrients."""
    text = raw_text or ""
    basis, serving_g, eq_basis = _detect_basis_and_serving(text)
    warnings: list[str] = []

    if not re.search(r"(?:per\s*)?(?:100\s*g|100\s*ml|per\s+serving)", text, flags=re.IGNORECASE):
        warnings.append("Nutrition basis not explicitly stated on label text; assumed per_100g provisionally.")

    # Strip basis-header phrases AFTER basis detection so "100 ml" / "53 g" are never
    # mistakenly matched as nutrient values (e.g., Energy 100 kcal or Fat 100 g).
    cleaned_text = re.sub(
        r"(?:per\s*)?100\s*(?:ml|g)\s*(?:/\s*\d+(?:\.\d+)?\s*(?:g|ml))?",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    cleaned_text = re.sub(
        r"serving\s+size\s*[:\-]?\s*\d+(?:\.\d+)?\s*(?:g|ml)\b",
        " ",
        cleaned_text,
        flags=re.IGNORECASE,
    )

    # Determine physical mass ceiling for per-100g / equivalent-mass sanity checks
    max_mass_g = 100.0
    if eq_basis:
        m_eq = re.search(r"/\s*(\d+(?:\.\d+)?)\s*g\b", eq_basis, flags=re.IGNORECASE)
        if m_eq:
            max_mass_g = float(m_eq.group(1))

    nutrients: dict[str, NutrientMeasurement] = {}
    used_value_spans: list[tuple[int, int]] = []

    def _span_overlaps(span: tuple[int, int]) -> bool:
        return any(not (span[1] <= s0 or span[0] >= s1) for s0, s1 in used_value_spans)

    for key, (expected_unit, label_patterns) in CORE_NUTRIENT_SPECS.items():
        found: NutrientMeasurement | None = None
        for label_pat in label_patterns:
            # Require explicit compatible units and same-line proximity; never reuse an OCR numeric token
            # already claimed by another nutrient.
            if key == "energy_kcal":
                for kcal_match in re.finditer(
                    rf"\b(?:{label_pat})\b[^\n\d]{{0,25}}(?:\d+(?:[.,]\d+)?\s*kJ\s*/\s*)?(\d+(?:[.,]\d+)?)\s*(kcal|kj)\b",
                    cleaned_text,
                    flags=re.IGNORECASE,
                ):
                    val_span = (kcal_match.start(1), kcal_match.end(2))
                    if _span_overlaps(val_span):
                        continue
                    num = float(kcal_match.group(1).replace(",", "."))
                    unit = kcal_match.group(2)
                    used_value_spans.append(val_span)
                    found = _normalize_value(
                        key, num, unit, expected_unit, basis, default_status, source, confidence
                    )
                    break
                if found is not None:
                    break
            else:
                for match in re.finditer(
                    rf"\b(?:{label_pat})\b[^\n\d]{{0,22}}([<>]?\s*\d+(?:[.,]\d+)?)\s*(mg|g|kg|mcg)\b",
                    cleaned_text,
                    flags=re.IGNORECASE,
                ):
                    val_span = (match.start(1), match.end(2))
                    if _span_overlaps(val_span):
                        continue
                    raw_num_str = match.group(1).lstrip("<> ").replace(",", ".")
                    num = float(raw_num_str)
                    unit = match.group(2)
                    candidate = _normalize_value(
                        key, num, unit, expected_unit, basis, default_status, source, confidence
                    )
                    if candidate.value is not None and expected_unit == "g" and candidate.value > max_mass_g + 0.5:
                        candidate = NutrientMeasurement(
                            key=key,
                            value=None,
                            unit=expected_unit,
                            basis=basis,
                            status="unavailable",
                            source=source,
                            confidence=confidence,
                            warning=(
                                f"Rejected implausible OCR value {candidate.value}g "
                                f"(exceeds reference mass {max_mass_g}g)."
                            ),
                        )
                    used_value_spans.append(val_span)
                    found = candidate
                    break
                if found is not None:
                    break

        if found is None:
            nutrients[key] = NutrientMeasurement(
                key=key,
                value=None,
                unit=expected_unit,
                basis=basis,
                status="unavailable",
                source=source,
                confidence=confidence,
            )
        else:
            nutrients[key] = found
            if found.warning:
                warnings.append(f"{key}: {found.warning}")

    # Cross-field consistency checks (never overwrite, only warn)
    sugars = nutrients["total_sugars_g"].value
    carbs = nutrients["carbs_g"].value
    if sugars is not None and carbs is not None and sugars > carbs + 0.5:
        warnings.append(
            f"Inconsistent OCR/label values: total_sugars_g ({sugars}g) exceeds carbs_g ({carbs}g)."
        )

    sat_fat = nutrients["saturated_fat_g"].value
    tot_fat = nutrients["total_fat_g"].value
    if sat_fat is not None and tot_fat is not None and sat_fat > tot_fat + 0.5:
        warnings.append(
            f"Inconsistent OCR/label values: saturated_fat_g ({sat_fat}g) exceeds total_fat_g ({tot_fat}g)."
        )

    # Derive sodium <-> salt ONLY if one is present and the other is unavailable (marked 'calculated')
    sodium = nutrients["sodium_mg"]
    salt = nutrients["salt_g"]
    if sodium.value is not None and salt.value is None:
        nutrients["salt_g"] = NutrientMeasurement(
            key="salt_g",
            value=round((sodium.value / 1000.0) * 2.5, 3),
            unit="g",
            basis=basis,
            status="calculated",
            source="calculated_from_sodium",
            confidence=sodium.confidence,
            warning="Calculated from sodium (salt_g = sodium_g * 2.5).",
        )
    elif salt.value is not None and sodium.value is None:
        nutrients["sodium_mg"] = NutrientMeasurement(
            key="sodium_mg",
            value=round((salt.value / 2.5) * 1000.0, 1),
            unit="mg",
            basis=basis,
            status="calculated",
            source="calculated_from_salt",
            confidence=salt.confidence,
            warning="Calculated from salt (sodium_mg = salt_g * 400).",
        )

    available_count = sum(1 for m in nutrients.values() if m.value is not None)
    completeness = round(available_count / len(CORE_NUTRIENT_SPECS), 3)

    return NutritionParseResult(
        basis_detected=basis,
        equivalent_basis=eq_basis,
        serving_size_g=serving_g,
        nutrients=nutrients,
        warnings=warnings,
        completeness_ratio=completeness,
    )
