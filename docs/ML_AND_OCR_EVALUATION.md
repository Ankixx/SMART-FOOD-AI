# SmartFood AI — Phase 2 OCR & Machine Learning Evaluation Report

**Generated:** 2026-12-08  
**Status:** Executed on real Open Food Facts data; all metrics observed directly from held-out test splits.

## 1. OCR Engine Evaluation & Hybrid Pipeline

### Image Preprocessing (`backend/app/ocr/preprocessor.py`)
1. Smart OpenCV scaling (`_resize_for_ocr`: target width 1000–2200 px using `INTER_CUBIC` / `INTER_AREA`).
2. Grayscale conversion and edge-based border auto-cropping (`_auto_crop_margins`).
3. Skew estimation via `cv2.minAreaRect` and affine rotation correction (`_estimate_skew_angle`, `_rotate_image`).
4. Bilateral denoising (`cv2.bilateralFilter`), CLAHE contrast enhancement, and Gaussian adaptive thresholding (`denoised_binary`).

### Engine Availability & Comparison
| Engine | Runtime Status | Notes |
|---|---|---|
| **RapidOCR (`rapidocr-onnxruntime==1.4.4`)** | **Available & Active** | Runs PaddleOCR PP-OCRv4 detection, orientation, and recognition models on ONNX Runtime without downgrading OpenCV. Scored `0.9704` confidence on synthetic label evaluation (`denoised_binary` variant). |
| **Tesseract (`pytesseract==0.3.13`)** | **Binary Missing (Blocker)** | `pytesseract` wrapper is installed and wired into `run_hybrid_ocr`, but `tesseract.exe` is not installed on this Windows machine (`tesseract_binary: False`). Hybrid fallback automatically selects RapidOCR and logs a transparent warning. |

## 2. Dataset Sources, Licensing & Leakage Controls

- **Source:** Open Food Facts API v2 (`https://world.openfoodfacts.org/api/v2/search`) across 17 food categories (`biscuits-and-cakes`, `sweet-snacks`, `salty-snacks`, `noodles`, `beverages`, `dairies`, `breakfast-cereals`, `sauces`, `breads`, `fruits-and-vegetables-based-foods`, `fats`, `oils`, `sugars`, `flours`, `honeys`, `milks`, `condiments`).
- **License:** Open Database License (**ODbL v1.0**).
- **Cleaned Dataset Size:** **2,432** records (`197` duplicate barcodes/product signatures removed; `13` physically implausible nutrition rows filtered).
- **Leakage & Contamination Prevention:**
  - Exact deduplication on `code` and normalized `(product_name, brand, ingredients_text)` signature before splitting.
  - `StratifiedGroupKFold` grouped on normalized `ingredients_text` (NOVA) and product `signature` (Nutrition Grade) into Train / Validation / Held-out Test splits.
  - Confirmed **0 code overlap** and **0 ingredient/group overlap** between Train+Val and Held-out Test for both models.
  - TF-IDF vectorizer (`nova_tfidf_logreg`) and `SimpleImputer(strategy="median", add_indicator=True)` (`nutrition_rf`) fitted strictly inside `scikit-learn` `Pipeline` objects on training folds only. Missing nutrients are **never** zero-filled.
- **Known Limitations:**
  - Crowd-sourced Open Food Facts entries may contain occasional regional labelling noise.
  - NOVA 4 ultra-processed foods are more prevalent in packaged groceries than NOVA 1/2/3 (`class_weight="balanced"` used during training).
  - Predictions are prototype ML screening aids, **not** official Nutri-Score or NOVA regulatory certifications.

## 3. Observed Held-Out Test Metrics (Version `v1.0.0`)

### Model 1: NOVA Food Processing Classification (`TF-IDF (1-2 ngrams) + Balanced Logistic Regression`)
- **Deduplicated rows:** 1,888 (Train: 1,259 | Val: 315 | Test: 314)
- **Tuned Hyperparameter (`C`):** `5.0` (Validation Macro F1: `0.8177`)
- **Held-Out Test Metrics:**
  - **Accuracy:** `0.8631` (86.31%)
  - **Macro Precision:** `0.8475`
  - **Macro Recall:** `0.8381`
  - **Macro F1:** `0.8410`
  - **Weighted F1:** `0.8640`

| NOVA Class | Precision | Recall | F1-Score | Support |
|---|---|---|---|---|
| **1** (Unprocessed/Minimally processed) | 0.8158 | 0.8378 | 0.8267 | 37 |
| **2** (Processed culinary ingredients) | 0.9167 | 0.7857 | 0.8462 | 42 |
| **3** (Processed foods) | 0.7465 | 0.8281 | 0.7852 | 64 |
| **4** (Ultra-processed foods) | 0.9112 | 0.9006 | 0.9059 | 171 |

Confusion Matrix (`rows=true [1,2,3,4], cols=pred [1,2,3,4]`):
```text
[[ 31,   2,   1,   3],
 [  1,  33,   5,   3],
 [  2,   0,  53,   9],
 [  4,   1,  12, 154]]
```

### Model 2: Nutritional Quality Grade (`MedianImputer(add_indicator=True) + Balanced RandomForestClassifier`)
- **Deduplicated rows:** 2,011 (Train: 1,340 | Val: 336 | Test: 335; minimum 4 available nutrients required)
- **Tuned Hyperparameters:** `n_estimators=150`, `max_depth=20` (Validation Macro F1: `0.7708`)
- **Held-Out Test Metrics:**
  - **Accuracy:** `0.8090` (80.90%)
  - **Macro Precision:** `0.8065`
  - **Macro Recall:** `0.8104`
  - **Macro F1:** `0.8082`
  - **Weighted F1:** `0.8083`

| Grade | Precision | Recall | F1-Score | Support |
|---|---|---|---|---|
| **A** | 0.7959 | 0.8478 | 0.8211 | 46 |
| **B** | 0.7467 | 0.7568 | 0.7517 | 74 |
| **C** | 0.7432 | 0.7051 | 0.7237 | 78 |
| **D** | 0.8302 | 0.8148 | 0.8224 | 54 |
| **E** | 0.9167 | 0.9277 | 0.9222 | 83 |

Confusion Matrix (`rows=true [A,B,C,D,E], cols=pred [A,B,C,D,E]`):
```text
[[39,  6,  1,  0,  0],
 [ 6, 56, 12,  0,  0],
 [ 4, 12, 55,  6,  1],
 [ 0,  0,  4, 44,  6],
 [ 0,  1,  2,  3, 77]]
```

## 4. Phase 6C ML Governance & Exported Visualizations (2026-12-10)
- **Trusted Artifact Verification:** `backend/app/ml/governance.py` verifies `nova_tfidf_logreg` (`v1.0.0`) and `nutrition_rf` (`v1.0.0`) SHA-256 digests against `backend/app/data/trusted_models.json` before runtime activation or reporting.
- **Exported Figures:** `scripts/export_results.py` generated 18 PNG/SVG chart pairs across `docs/results/ml/`, `docs/results/progress/`, and `docs/results/testing/`, summarized in [RESULTS_SUMMARY.md](file:///c:/Users/ASUS/OneDrive/Desktop/SMART-FOOD-AI/docs/results/RESULTS_SUMMARY.md).
- **Pending Verification:** Real-label OCR benchmarking remains pending (not fabricated).
