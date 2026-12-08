"""Hybrid OCR engine combining RapidOCR (PaddleOCR PP-OCRv4 ONNX) and Tesseract with evidence-based selection."""

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
import re
import shutil
from typing import Any

import numpy as np
import pytesseract
from rapidocr_onnxruntime import RapidOCR

from app.core.config import get_settings
from app.ocr.preprocessor import build_ocr_candidate_images, preprocess_label_image

_FOOD_LABEL_KEYWORDS = (
    "ingredients",
    "nutrition",
    "nutritional",
    "energy",
    "protein",
    "carbohydrate",
    "sugar",
    "fat",
    "saturated",
    "trans",
    "sodium",
    "salt",
    "allergen",
    "contains",
    "may contain",
    "per 100",
    "serving",
    "kcal",
)


@dataclass
class OCRCandidateResult:
    engine: str
    variant: str
    text: str
    mean_confidence: float
    evidence_score: float
    line_count: int


@dataclass
class HybridOCRResult:
    selected_engine: str
    selected_variant: str
    text: str
    mean_confidence: float
    evidence_score: float
    engine_availability: dict[str, bool]
    candidates_evaluated: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    preprocessing_meta: dict[str, Any] = field(default_factory=dict)


@lru_cache(maxsize=1)
def _get_rapidocr_engine() -> RapidOCR:
    return RapidOCR()


def _resolve_tesseract_cmd() -> str | None:
    """Resolve Tesseract binary from configured TESSERACT_CMD env setting, PATH, or default Windows install."""
    configured = get_settings().tesseract_cmd.strip()
    if configured:
        if Path(configured).is_file():
            pytesseract.pytesseract.tesseract_cmd = configured
            return configured
        found_cfg = shutil.which(configured)
        if found_cfg:
            pytesseract.pytesseract.tesseract_cmd = found_cfg
            return found_cfg
    on_path = shutil.which("tesseract")
    if on_path:
        pytesseract.pytesseract.tesseract_cmd = on_path
        return on_path
    win_default = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if win_default.is_file():
        pytesseract.pytesseract.tesseract_cmd = str(win_default)
        return str(win_default)
    return None


def check_ocr_engines() -> dict[str, bool]:
    """Report which OCR engines are actually runnable in the current environment."""
    tesseract_path = _resolve_tesseract_cmd()
    rapidocr_ok = True
    try:
        _get_rapidocr_engine()
    except Exception:
        rapidocr_ok = False
    return {
        "rapidocr_paddle_ppocrv4": rapidocr_ok,
        "tesseract_binary": bool(tesseract_path),
    }


def score_ocr_candidate(text: str, confidence: float) -> float:
    """Score an OCR output based on confidence, readable tokens, and food-label domain signals."""
    if not text or not text.strip():
        return 0.0
    clean = text.strip()
    alpha_num = sum(ch.isalnum() for ch in clean)
    total = max(1, len(clean))
    readability_ratio = alpha_num / total

    lower = clean.lower()
    keyword_hits = sum(1 for kw in _FOOD_LABEL_KEYWORDS if kw in lower)
    numeric_unit_hits = len(re.findall(r"\b\d+(?:[.,]\d+)?\s*(?:g|mg|kcal|kj|%)\b", lower))

    length_score = min(len(clean) / 400.0, 1.0) * 20.0
    conf_score = max(0.0, min(confidence, 1.0)) * 35.0
    domain_score = min(keyword_hits * 4.5 + numeric_unit_hits * 1.5, 35.0)
    quality_score = readability_ratio * 10.0
    return round(conf_score + domain_score + length_score + quality_score, 2)


def _run_rapidocr(image: np.ndarray) -> tuple[str, float, int]:
    engine = _get_rapidocr_engine()
    result, _ = engine(image)
    if not result:
        return "", 0.0, 0
    lines: list[str] = []
    confs: list[float] = []
    for item in result:
        # item format: [bbox, text, confidence]
        if len(item) >= 3 and item[1]:
            lines.append(str(item[1]).strip())
            try:
                confs.append(float(item[2]))
            except (TypeError, ValueError):
                pass
    joined = "\n".join(lines)
    mean_conf = float(sum(confs) / len(confs)) if confs else 0.0
    return joined, round(mean_conf, 4), len(lines)


def _run_tesseract(image: np.ndarray) -> tuple[str, float, int]:
    data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT, config="--psm 6")
    words: list[str] = []
    confs: list[float] = []
    for text_val, conf_val in zip(data.get("text", []), data.get("conf", [])):
        token = str(text_val).strip()
        try:
            c = float(conf_val)
        except (TypeError, ValueError):
            c = -1.0
        if token and c >= 0:
            words.append(token)
            confs.append(c / 100.0)
    full_text = pytesseract.image_to_string(image, config="--psm 6").strip()
    lines = [ln for ln in full_text.splitlines() if ln.strip()]
    mean_conf = float(sum(confs) / len(confs)) if confs else 0.0
    return full_text, round(mean_conf, 4), len(lines)


def run_hybrid_ocr(image_bytes: bytes) -> HybridOCRResult:
    """Preprocess image with OpenCV, evaluate available OCR engines across variants, and pick best candidate."""
    availability = check_ocr_engines()
    warnings: list[str] = []
    if not availability["tesseract_binary"]:
        warnings.append("Tesseract OCR binary not installed locally; using RapidOCR (PaddleOCR PP-OCRv4 ONNX) only.")
    if not availability["rapidocr_paddle_ppocrv4"] and not availability["tesseract_binary"]:
        return HybridOCRResult(
            selected_engine="none",
            selected_variant="none",
            text="",
            mean_confidence=0.0,
            evidence_score=0.0,
            engine_availability=availability,
            warnings=warnings + ["No OCR engine is currently available."],
        )

    variants = preprocess_label_image(image_bytes)
    candidate_images = build_ocr_candidate_images(variants)
    candidates: list[OCRCandidateResult] = []

    for variant_name, img in candidate_images.items():
        if availability["rapidocr_paddle_ppocrv4"]:
            try:
                text, conf, n_lines = _run_rapidocr(img)
                candidates.append(
                    OCRCandidateResult(
                        engine="rapidocr_paddle_ppocrv4",
                        variant=variant_name,
                        text=text,
                        mean_confidence=conf,
                        evidence_score=score_ocr_candidate(text, conf),
                        line_count=n_lines,
                    )
                )
            except Exception as exc:
                warnings.append(f"RapidOCR failed on {variant_name}: {exc.__class__.__name__}")

        if availability["tesseract_binary"]:
            try:
                text, conf, n_lines = _run_tesseract(img)
                candidates.append(
                    OCRCandidateResult(
                        engine="tesseract",
                        variant=variant_name,
                        text=text,
                        mean_confidence=conf,
                        evidence_score=score_ocr_candidate(text, conf),
                        line_count=n_lines,
                    )
                )
            except Exception as exc:
                warnings.append(f"Tesseract failed on {variant_name}: {exc.__class__.__name__}")

    if not candidates:
        return HybridOCRResult(
            selected_engine="none",
            selected_variant="none",
            text="",
            mean_confidence=0.0,
            evidence_score=0.0,
            engine_availability=availability,
            warnings=warnings + ["OCR produced no readable candidates."],
            preprocessing_meta={
                "deskew_angle_deg": variants.deskew_angle_deg,
                "original_shape": variants.original_shape,
                "processed_shape": variants.processed_shape,
            },
        )

    best = max(candidates, key=lambda c: c.evidence_score)
    if best.mean_confidence < 0.65:
        warnings.append(
            f"Low OCR confidence ({best.mean_confidence:.2f}); extracted nutrition and ingredients remain provisional."
        )
    if not best.text.strip():
        warnings.append("OCR detected no readable text on label image.")

    return HybridOCRResult(
        selected_engine=best.engine,
        selected_variant=best.variant,
        text=best.text,
        mean_confidence=best.mean_confidence,
        evidence_score=best.evidence_score,
        engine_availability=availability,
        candidates_evaluated=[
            {
                "engine": c.engine,
                "variant": c.variant,
                "mean_confidence": c.mean_confidence,
                "evidence_score": c.evidence_score,
                "line_count": c.line_count,
                "char_count": len(c.text),
            }
            for c in candidates
        ],
        warnings=warnings,
        preprocessing_meta={
            "deskew_angle_deg": variants.deskew_angle_deg,
            "original_shape": list(variants.original_shape),
            "processed_shape": list(variants.processed_shape),
        },
    )
