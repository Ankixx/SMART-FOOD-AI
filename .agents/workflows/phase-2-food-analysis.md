---
description: Phase 2 - Core food analysis engine, OCR, ingredient knowledge base, nutrition parser and ML model development
---

# Phase 2: Core Food Analysis & ML Engine

1. Build OpenCV image preprocessing pipeline (resize, grayscale, contrast normalization, denoise, deskew/rotation, panel cropping) and evaluate PaddleOCR vs Tesseract on real label samples with fallback support.
2. Build structured nutrition parser (energy, protein, carbs, total/added sugars, total/saturated/trans fat, fibre, cholesterol, sodium, salt) supporting per-100g and per-serving bases with explicit reliability/uncertainty tags.
3. Build ingredient knowledge base, additive recognizer (INS/E-numbers, bracketed codes, functional classes and explanations), allergen detector (deduplication, may-contain/cross-contact, vegetarian/vegan screening).
4. Acquire appropriately licensed datasets (e.g., Open Food Facts export), inspect for leakage, duplicates, class imbalance, and noisy labels, then train & evaluate:
   - Model 1: TF-IDF + Logistic Regression (NOVA 1–4 classification)
   - Model 2: Random Forest (nutritional quality classification)
   Save model artifacts, classification reports, confusion matrices, and dataset limitations docs without fabricating metrics.
5. Add unit & regression tests across at least six food categories. Update `PROGRESS.md` and report.
