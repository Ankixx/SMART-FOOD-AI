"""OpenCV preprocessing pipeline for packaged food label images."""

from dataclasses import dataclass
import math
from typing import Dict

import cv2
import numpy as np


@dataclass
class PreprocessedVariants:
    """Multiple OpenCV-processed image variants for candidate OCR evaluation."""

    resized_bgr: np.ndarray
    grayscale: np.ndarray
    clahe_enhanced: np.ndarray
    denoised_binary: np.ndarray
    deskew_angle_deg: float
    original_shape: tuple[int, int]
    processed_shape: tuple[int, int]


def decode_image_bytes(image_bytes: bytes) -> np.ndarray:
    """Decode raw image bytes safely into an OpenCV BGR array."""
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Unable to decode image bytes. Unsupported or corrupted image file.")
    return img


def _resize_for_ocr(img: np.ndarray, min_width: int = 1000, max_width: int = 2200) -> np.ndarray:
    height, width = img.shape[:2]
    if width == 0 or height == 0:
        return img
    if width < min_width:
        scale = min(min_width / width, 2.5)
    elif width > max_width:
        scale = max_width / width
    else:
        return img
    new_w = max(1, int(round(width * scale)))
    new_h = max(1, int(round(height * scale)))
    interp = cv2.INTER_CUBIC if scale > 1.0 else cv2.INTER_AREA
    return cv2.resize(img, (new_w, new_h), interpolation=interp)


def _auto_crop_margins(gray: np.ndarray) -> np.ndarray:
    """Crop uniform dark/light borders around a label without clipping text."""
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 40, 140)
    coords = cv2.findNonZero(edges)
    if coords is None:
        return gray
    x, y, w, h = cv2.boundingRect(coords)
    img_h, img_w = gray.shape[:2]
    # Only crop if bounding box covers a meaningful inner region
    if w < img_w * 0.25 or h < img_h * 0.25:
        return gray
    pad_x = int(img_w * 0.03)
    pad_y = int(img_h * 0.03)
    x0 = max(0, x - pad_x)
    y0 = max(0, y - pad_y)
    x1 = min(img_w, x + w + pad_x)
    y1 = min(img_h, y + h + pad_y)
    return gray[y0:y1, x0:x1]


def _estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate small skew angles (-15 to +15 degrees) using minAreaRect on text edges."""
    thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < 100:
        return 0.0
    # Sample at most 15000 points for speed
    if len(coords) > 15000:
        step = max(1, len(coords) // 15000)
        coords = coords[::step]
    rect = cv2.minAreaRect(coords[:, ::-1].astype(np.float32))
    angle = rect[-1]
    if angle < -45:
        angle = 90 + angle
    elif angle > 45:
        angle = angle - 90
    if abs(angle) < 0.8 or abs(angle) > 15.0:
        return 0.0
    return float(round(angle, 2))


def _rotate_image(img: np.ndarray, angle_deg: float) -> np.ndarray:
    if abs(angle_deg) < 0.5:
        return img
    h, w = img.shape[:2]
    center = (w / 2.0, h / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle_deg, 1.0)
    cos_a = abs(matrix[0, 0])
    sin_a = abs(matrix[0, 1])
    new_w = int((h * sin_a) + (w * cos_a))
    new_h = int((h * cos_a) + (w * sin_a))
    matrix[0, 2] += (new_w / 2.0) - center[0]
    matrix[1, 2] += (new_h / 2.0) - center[1]
    border_val = (255, 255, 255) if img.ndim == 3 else 255
    return cv2.warpAffine(img, matrix, (new_w, new_h), flags=cv2.INTER_CUBIC, borderValue=border_val)


def preprocess_label_image(image_bytes: bytes) -> PreprocessedVariants:
    """Run OpenCV resizing, grayscale, auto-crop, deskew, CLAHE contrast, and adaptive binarization."""
    bgr = decode_image_bytes(image_bytes)
    orig_h, orig_w = bgr.shape[:2]

    resized = _resize_for_ocr(bgr)
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    cropped_gray = _auto_crop_margins(gray)

    skew_angle = _estimate_skew_angle(cropped_gray)
    if not math.isclose(skew_angle, 0.0):
        cropped_gray = _rotate_image(cropped_gray, skew_angle)
        resized = _rotate_image(resized, skew_angle)

    denoised = cv2.bilateralFilter(cropped_gray, d=5, sigmaColor=50, sigmaSpace=50)
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)

    binary = cv2.adaptiveThreshold(
        enhanced,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        11,
    )

    proc_h, proc_w = enhanced.shape[:2]
    return PreprocessedVariants(
        resized_bgr=resized,
        grayscale=cropped_gray,
        clahe_enhanced=enhanced,
        denoised_binary=binary,
        deskew_angle_deg=skew_angle,
        original_shape=(orig_h, orig_w),
        processed_shape=(proc_h, proc_w),
    )


def build_ocr_candidate_images(variants: PreprocessedVariants) -> Dict[str, np.ndarray]:
    """Return named OpenCV image variants to evaluate with OCR engines."""
    return {
        "resized_bgr": variants.resized_bgr,
        "clahe_enhanced": variants.clahe_enhanced,
        "denoised_binary": variants.denoised_binary,
    }
