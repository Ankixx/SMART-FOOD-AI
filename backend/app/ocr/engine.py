"""Hybrid OCR engine combining RapidOCR (PaddleOCR PP-OCRv4 ONNX) and Tesseract with evidence-based selection."""

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
import re
import shutil
from typing import Any

import cv2
import numpy as np
import pytesseract
from rapidocr_onnxruntime import RapidOCR

from app.core.config import get_settings
from app.ocr.preprocessor import (
    build_ocr_candidate_images,
    preprocess_label_image,
    unwrap_circular_label,
)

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


def _reconstruct_lines_from_bboxes(result: list[Any]) -> tuple[list[str], list[float]]:
    """Cluster RapidOCR bounding boxes into horizontal rows and sort left-to-right for table reconstruction."""
    boxes: list[dict[str, Any]] = []
    confs: list[float] = []
    heights: list[float] = []

    for item in result:
        if len(item) < 3 or not item[1]:
            continue
        text = str(item[1]).strip()
        if not text:
            continue
        bbox = item[0]
        try:
            conf = float(item[2])
            confs.append(conf)
        except (TypeError, ValueError):
            pass

        if isinstance(bbox, (list, tuple)) and len(bbox) >= 4:
            xs = [float(pt[0]) for pt in bbox]
            ys = [float(pt[1]) for pt in bbox]
            x_left = min(xs)
            y_top = min(ys)
            y_bottom = max(ys)
            y_center = (y_top + y_bottom) / 2.0
            h = max(4.0, y_bottom - y_top)
            heights.append(h)
        else:
            x_left = 0.0
            y_center = float(len(boxes) * 20)

        boxes.append({"x_left": x_left, "y_center": y_center, "text": text})

    if not boxes:
        return [], confs

    median_h = float(np.median(heights)) if heights else 20.0
    row_tol = max(10.0, median_h * 0.6)

    boxes.sort(key=lambda b: (b["y_center"], b["x_left"]))
    rows: list[list[dict[str, Any]]] = []
    for box in boxes:
        placed = False
        for row in rows:
            row_y = sum(b["y_center"] for b in row) / len(row)
            if abs(box["y_center"] - row_y) <= row_tol:
                row.append(box)
                placed = True
                break
        if not placed:
            rows.append([box])

    lines: list[str] = []
    for row in rows:
        row.sort(key=lambda b: b["x_left"])
        lines.append("  ".join(b["text"] for b in row))
    return lines, confs


def _run_rapidocr(image: np.ndarray) -> tuple[str, float, int]:
    engine = _get_rapidocr_engine()
    result, _ = engine(image)
    if not result:
        return "", 0.0, 0
    lines, confs = _reconstruct_lines_from_bboxes(result)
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

    # Automatic orientation & circular unwrapping fallback when initial orientation has low domain evidence
    if availability["rapidocr_paddle_ppocrv4"] and best.evidence_score < 22.0:
        rotations = {
            "rot90_clahe": cv2.rotate(variants.clahe_enhanced, cv2.ROTATE_90_CLOCKWISE),
            "rot180_clahe": cv2.rotate(variants.clahe_enhanced, cv2.ROTATE_180),
            "rot270_clahe": cv2.rotate(variants.clahe_enhanced, cv2.ROTATE_90_COUNTERCLOCKWISE),
            "circular_unwrap": unwrap_circular_label(variants.clahe_enhanced),
        }
        for r_name, r_img in rotations.items():
            try:
                text, conf, n_lines = _run_rapidocr(r_img)
                cand = OCRCandidateResult(
                    engine="rapidocr_paddle_ppocrv4",
                    variant=r_name,
                    text=text,
                    mean_confidence=conf,
                    evidence_score=score_ocr_candidate(text, conf),
                    line_count=n_lines,
                )
                candidates.append(cand)
            except Exception as exc:
                warnings.append(f"RapidOCR failed on {r_name}: {exc.__class__.__name__}")
        best = max(candidates, key=lambda c: c.evidence_score)

    # Region-based OCR pass to recover dense table/ingredient/date lines missed on full-frame
    merged_text = best.text
    if availability["rapidocr_paddle_ppocrv4"] and variants.region_crops:
        seen_lines = {ln.strip().lower() for ln in merged_text.splitlines() if ln.strip()}
        extra_lines: list[str] = []
        for reg_name, reg_img in variants.region_crops:
            try:
                reg_text, reg_conf, reg_n = _run_rapidocr(reg_img)
                candidates.append(
                    OCRCandidateResult(
                        engine="rapidocr_paddle_ppocrv4",
                        variant=reg_name,
                        text=reg_text,
                        mean_confidence=reg_conf,
                        evidence_score=score_ocr_candidate(reg_text, reg_conf),
                        line_count=reg_n,
                    )
                )
                if reg_conf >= 0.65:
                    for ln in reg_text.splitlines():
                        clean_ln = ln.strip()
                        if clean_ln and clean_ln.lower() not in seen_lines:
                            seen_lines.add(clean_ln.lower())
                            extra_lines.append(clean_ln)
            except Exception:
                continue
        if extra_lines:
            merged_text = (merged_text + "\n" + "\n".join(extra_lines)).strip()

    if best.mean_confidence < 0.65:
        warnings.append(
            f"Low OCR confidence ({best.mean_confidence:.2f}); extracted nutrition and ingredients remain provisional."
        )
    if not merged_text.strip():
        warnings.append("OCR detected no readable text on label image.")

    return HybridOCRResult(
        selected_engine=best.engine,
        selected_variant=best.variant,
        text=merged_text,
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
            "perspective_corrected": variants.perspective_corrected,
            "region_crops_count": len(variants.region_crops),
            "original_shape": list(variants.original_shape),
            "processed_shape": list(variants.processed_shape),
        },
    )
