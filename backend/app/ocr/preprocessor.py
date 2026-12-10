"""OpenCV preprocessing pipeline for packaged food label images."""

from dataclasses import dataclass, field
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
    perspective_corrected: bool = False
    region_crops: list[tuple[str, np.ndarray]] = field(default_factory=list)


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


def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    rect = np.zeros((4, 2), dtype=np.float32)
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]  # top-left
    rect[2] = pts[np.argmax(s)]  # bottom-right
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]  # top-right
    rect[3] = pts[np.argmax(diff)]  # bottom-left
    return rect


def _correct_perspective_quad(bgr: np.ndarray) -> tuple[np.ndarray, bool]:
    """Detect a large 4-corner label/panel contour and warp to a flat front-facing view."""
    h, w = bgr.shape[:2]
    img_area = float(h * w)
    if img_area <= 0:
        return bgr, False

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < img_area * 0.25 or area > img_area * 0.96:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            pts = _order_quad_points(approx.reshape(4, 2).astype(np.float32))
            tl, tr, br, bl = pts
            width_a = np.linalg.norm(br - bl)
            width_b = np.linalg.norm(tr - tl)
            height_a = np.linalg.norm(tr - br)
            height_b = np.linalg.norm(tl - bl)
            max_w = int(max(width_a, width_b))
            max_h = int(max(height_a, height_b))
            if max_w < 200 or max_h < 200:
                continue
            dst = np.array(
                [[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]],
                dtype=np.float32,
            )
            matrix = cv2.getPerspectiveTransform(pts, dst)
            warped = cv2.warpPerspective(bgr, matrix, (max_w, max_h), flags=cv2.INTER_CUBIC)
            return warped, True

    return bgr, False


def _auto_crop_margins(gray: np.ndarray) -> np.ndarray:
    """Crop uniform dark/light borders around a label without clipping text."""
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 40, 140)
    coords = cv2.findNonZero(edges)
    if coords is None:
        return gray
    x, y, w, h = cv2.boundingRect(coords)
    img_h, img_w = gray.shape[:2]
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


def extract_label_regions(gray: np.ndarray, max_regions: int = 4) -> list[tuple[str, np.ndarray]]:
    """Detect dense text-block regions (nutrition tables, ingredients blocks, date stamps) for focused OCR."""
    h, w = gray.shape[:2]
    if h < 120 or w < 120:
        return []

    grad_x = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    grad_x = cv2.convertScaleAbs(grad_x)
    _, thresh = cv2.threshold(grad_x, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    kx = max(15, w // 30)
    ky = max(5, h // 90)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kx, ky))
    connected = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
    connected = cv2.dilate(connected, np.ones((5, 5), np.uint8), iterations=1)

    contours, _ = cv2.findContours(connected, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    img_area = float(h * w)
    boxes: list[tuple[int, int, int, int, float]] = []
    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        area = float(bw * bh)
        if area < img_area * 0.03 or area > img_area * 0.85:
            continue
        if bw < 80 or bh < 35:
            continue
        boxes.append((x, y, bw, bh, area))

    boxes.sort(key=lambda b: b[4], reverse=True)
    regions: list[tuple[str, np.ndarray]] = []
    for idx, (x, y, bw, bh, _) in enumerate(boxes[:max_regions]):
        pad_x = max(8, int(bw * 0.04))
        pad_y = max(8, int(bh * 0.06))
        x0 = max(0, x - pad_x)
        y0 = max(0, y - pad_y)
        x1 = min(w, x + bw + pad_x)
        y1 = min(h, y + bh + pad_y)
        crop = gray[y0:y1, x0:x1]
        if crop.shape[1] < 600:
            crop = _resize_for_ocr(crop, min_width=800, max_width=1600)
        regions.append((f"region_{idx + 1}", crop))
    return regions


def unwrap_circular_label(img: np.ndarray) -> np.ndarray:
    """Polar-unwrap curved/circular tub or lid text into a horizontal strip."""
    h, w = img.shape[:2]
    center = (w / 2.0, h / 2.0)
    max_radius = min(w, h) / 2.0
    if max_radius < 40:
        return img
    polar = cv2.warpPolar(
        img,
        (int(max_radius), int(2 * math.pi * max_radius)),
        center,
        max_radius,
        cv2.WARP_POLAR_LINEAR + cv2.INTER_CUBIC,
    )
    return cv2.rotate(polar, cv2.ROTATE_90_COUNTERCLOCKWISE)


def preprocess_label_image(image_bytes: bytes) -> PreprocessedVariants:
    """Run OpenCV perspective correction, resizing, auto-crop, deskew, CLAHE, binarization, and region crops."""
    bgr = decode_image_bytes(image_bytes)
    orig_h, orig_w = bgr.shape[:2]

    bgr, perspective_corrected = _correct_perspective_quad(bgr)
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

    regions = extract_label_regions(enhanced)
    proc_h, proc_w = enhanced.shape[:2]
    return PreprocessedVariants(
        resized_bgr=resized,
        grayscale=cropped_gray,
        clahe_enhanced=enhanced,
        denoised_binary=binary,
        deskew_angle_deg=skew_angle,
        original_shape=(orig_h, orig_w),
        processed_shape=(proc_h, proc_w),
        perspective_corrected=perspective_corrected,
        region_crops=regions,
    )


def build_ocr_candidate_images(variants: PreprocessedVariants) -> Dict[str, np.ndarray]:
    """Return named OpenCV image variants to evaluate with OCR engines."""
    return {
        "resized_bgr": variants.resized_bgr,
        "clahe_enhanced": variants.clahe_enhanced,
        "denoised_binary": variants.denoised_binary,
    }
