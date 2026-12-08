# Data integrity and honesty rules

- Distinguish every value as: `unavailable`, `verified`, `provisional_ocr`, or `calculated`. Missing is never zero.
- Never invent product prices, availability, or official retailer invoices; grocery basket bills must be clearly labelled as purchase estimates built from manually entered or verified prices.
- Never claim food-related complaints have been submitted to government authorities without an actual authorized submission.
- Multilingual translations (`en`, `kn`, `hi`, extensible) must always preserve the original label text and clearly mark translated fields.
- Never silently convert corrupted units. Preserve OCR uncertainty warnings.
- Data fusion (barcode DB + OCR + optional AI vision + user corrections): validate barcode, name, brand, variant, quantity, formulation, and nutrition basis before combining. Never merge different products or formulations. Track the source of each field. Flag conflicts; never silently overwrite.
- Do not label additives or artificial ingredients harmful merely for being present. Explain their functional role and regulatory/context notes neutrally.
- Do not declare a label non-compliant just because OCR failed to read text.
- Hybrid OCR: evaluate PaddleOCR and Tesseract on real label images with OpenCV preprocessing. Keep an explicit fallback path and log OCR quality metrics.
- Optional Gemini AI vision must live strictly behind a backend `.env` key, require explicit user consent before sending images, and never be required for core functionality.
- ML models (NOVA TF-IDF + Logistic Regression; Nutrition Grade Random Forest): train on appropriately sourced, licensed datasets; check for data leakage, duplicate products, class imbalance, and unreliable labels; evaluate with train-validation-test splits, classification reports, and confusion matrices. Never fabricate accuracy.
- Never present ML outputs as medical or food-safety certification. Thresholds are prototype screening rules, clearly labelled, and configurable. Do not diagnose or prescribe. Blood group must never drive nutritional advice without scientifically validated evidence.
- Do not auto-retrain on unverified user feedback.
