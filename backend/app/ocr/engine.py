"""Hybrid OCR engine combining RapidOCR (PaddleOCR PP-OCRv4 ONNX) and Tesseract with evidence-based selection."""

from dataclasses import dataclass, field
from functools import lru_cache
import logging
from pathlib import Path
import re
import shutil
from time import perf_counter
from threading import RLock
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

logger = logging.getLogger(__name__)
_rapidocr_lock = RLock()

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
    timings_ms: dict[str, int] = field(default_factory=dict)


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
    # RapidOCR keeps mutable intermediate state; serialize shared-engine calls.
    with _rapidocr_lock:
        engine = _get_rapidocr_engine()
        result, _ = engine(image)
    if not result:
        return "", 0.0, 0
    lines, confs = _reconstruct_lines_from_bboxes(result)
    joined = "\n".join(lines)
    mean_conf = float(sum(confs) / len(confs)) if confs else 0.0
    return joined, round(mean_conf, 4), len(lines)


def _run_tesseract(image: np.ndarray) -> tuple[str, float, int]:
    data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT, config="--psm 6", timeout=12)
    line_words: dict[tuple[int, int, int], list[tuple[int, str]]] = {}
    confs: list[float] = []
    fields = ("block_num", "par_num", "line_num", "word_num")
    for index, (text_val, conf_val) in enumerate(
        zip(data.get("text", []), data.get("conf", []))
    ):
        token = str(text_val).strip()
        if not token:
            continue
        try:
            c = float(conf_val)
        except (TypeError, ValueError):
            c = -1.0
        try:
            block, paragraph, line, word = (
                int(data[field][index]) for field in fields
            )
        except (IndexError, KeyError, TypeError, ValueError):
            block, paragraph, line, word = 0, 0, index, index
        line_words.setdefault((block, paragraph, line), []).append((word, token))
        if c >= 0:
            confs.append(c / 100.0)
    lines = [
        " ".join(token for _, token in sorted(words))
        for words in line_words.values()
    ]
    full_text = "\n".join(lines)
    mean_conf = float(sum(confs) / len(confs)) if confs else 0.0
    return full_text, round(mean_conf, 4), len(lines)


def run_hybrid_ocr(image_bytes: bytes) -> HybridOCRResult:
    """Preprocess image with OpenCV, evaluate available OCR engines across variants, and pick best candidate."""
    total_started = perf_counter()
    engine_check_started = perf_counter()
    availability = check_ocr_engines()
    engine_check_ms = round((perf_counter() - engine_check_started) * 1000)
    warnings: list[str] = []
    if not availability["tesseract_binary"]:
        warnings.append("Tesseract OCR binary not installed locally; using RapidOCR (PaddleOCR PP-OCRv4 ONNX) only.")
    if not availability["rapidocr_paddle_ppocrv4"] and not availability["tesseract_binary"]:
        timings_ms = {
            "engine_check": engine_check_ms,
            "preprocessing": 0,
            "recognition": 0,
            "total": round((perf_counter() - total_started) * 1000),
        }
        return HybridOCRResult(
            selected_engine="none",
            selected_variant="none",
            text="",
            mean_confidence=0.0,
            evidence_score=0.0,
            engine_availability=availability,
            warnings=warnings + ["No OCR engine is currently available."],
            timings_ms=timings_ms,
        )

    preprocessing_started = perf_counter()
    variants = preprocess_label_image(image_bytes)
    candidate_images = build_ocr_candidate_images(variants)
    preprocessing_ms = round((perf_counter() - preprocessing_started) * 1000)
    candidates: list[OCRCandidateResult] = []
    recognition_started = perf_counter()
    primary_variant_names = [
        name
        for name in ("clahe_enhanced", "resized_bgr")
        if name in candidate_images
    ]
    if not primary_variant_names:
        primary_variant_names = list(candidate_images)

    for variant_name in primary_variant_names:
        if candidates and candidates[-1].mean_confidence >= 0.9 and candidates[-1].evidence_score >= 70:
            break
        img = candidate_images[variant_name]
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

    if availability["tesseract_binary"] and primary_variant_names:
        rapid_candidates = [
            candidate
            for candidate in candidates
            if candidate.engine == "rapidocr_paddle_ppocrv4"
        ]
        tesseract_variant = (
            max(rapid_candidates, key=lambda candidate: candidate.evidence_score).variant
            if rapid_candidates
            else primary_variant_names[0]
        )
        try:
            text, conf, n_lines = _run_tesseract(candidate_images[tesseract_variant])
            candidates.append(
                OCRCandidateResult(
                    engine="tesseract",
                    variant=tesseract_variant,
                    text=text,
                    mean_confidence=conf,
                    evidence_score=score_ocr_candidate(text, conf),
                    line_count=n_lines,
                )
            )
        except Exception as exc:
            warnings.append(f"Tesseract failed on {tesseract_variant}: {exc.__class__.__name__}")

    if not candidates:
        recognition_ms = round((perf_counter() - recognition_started) * 1000)
        timings_ms = {
            "engine_check": engine_check_ms,
            "preprocessing": preprocessing_ms,
            "recognition": recognition_ms,
            "total": round((perf_counter() - total_started) * 1000),
        }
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
            timings_ms=timings_ms,
        )

    best = max(candidates, key=lambda c: c.evidence_score)

    if best.evidence_score < 22.0 and "denoised_binary" in candidate_images:
        binary = candidate_images["denoised_binary"]
        if availability["rapidocr_paddle_ppocrv4"]:
            try:
                text, conf, n_lines = _run_rapidocr(binary)
                candidates.append(
                    OCRCandidateResult(
                        engine="rapidocr_paddle_ppocrv4",
                        variant="denoised_binary",
                        text=text,
                        mean_confidence=conf,
                        evidence_score=score_ocr_candidate(text, conf),
                        line_count=n_lines,
                    )
                )
            except Exception as exc:
                warnings.append(f"RapidOCR failed on denoised_binary: {exc.__class__.__name__}")
        best = max(candidates, key=lambda c: c.evidence_score)
        if best.evidence_score < 22.0 and availability["tesseract_binary"]:
            try:
                text, conf, n_lines = _run_tesseract(binary)
                candidates.append(
                    OCRCandidateResult(
                        engine="tesseract",
                        variant="denoised_binary",
                        text=text,
                        mean_confidence=conf,
                        evidence_score=score_ocr_candidate(text, conf),
                        line_count=n_lines,
                    )
                )
            except Exception as exc:
                warnings.append(f"Tesseract failed on denoised_binary: {exc.__class__.__name__}")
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
            if perf_counter() - recognition_started >= 20:
                warnings.append("OCR recovery budget reached; verify unreadable label fields manually.")
                break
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
            if perf_counter() - recognition_started >= 20:
                warnings.append("OCR region budget reached; verify small print manually.")
                break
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

    recognition_ms = round((perf_counter() - recognition_started) * 1000)
    timings_ms = {
        "engine_check": engine_check_ms,
        "preprocessing": preprocessing_ms,
        "recognition": recognition_ms,
        "total": round((perf_counter() - total_started) * 1000),
    }
    logger.info(
        "OCR completed input_bytes=%d engine_check_ms=%d preprocessing_ms=%d "
        "recognition_ms=%d total_ms=%d candidates=%d selected_engine=%s",
        len(image_bytes),
        engine_check_ms,
        preprocessing_ms,
        recognition_ms,
        timings_ms["total"],
        len(candidates),
        best.engine,
    )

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
        timings_ms=timings_ms,
    )
