"""Extensible multilingual translation helpers (English, Kannada, Hindi) preserving original label text."""

from typing import Any

SUPPORTED_LANGUAGES = ("en", "kn", "hi")

_VERDICT_TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        "BUY — CONDITIONAL CHOICE": "BUY — CONDITIONAL CHOICE",
        "BUY WITH CAUTION": "BUY WITH CAUTION",
        "AVOID BUYING": "AVOID BUYING",
        "VERIFY BEFORE BUYING": "VERIFY BEFORE BUYING",
    },
    "kn": {
        "BUY — CONDITIONAL CHOICE": "ಖರೀದಿಸಬಹುದು — ಷರತ್ತುಬದ್ಧ ಆಯ್ಕೆ",
        "BUY WITH CAUTION": "ಎಚ್ಚರಿಕೆಯಿಂದ ಖರೀದಿಸಿ",
        "AVOID BUYING": "ಖರೀದಿಸುವುದನ್ನು ತಪ್ಪಿಸಿ",
        "VERIFY BEFORE BUYING": "ಖರೀದಿಸುವ ಮೊದಲು ಪರಿಶೀಲಿಸಿ",
    },
    "hi": {
        "BUY — CONDITIONAL CHOICE": "खरीद सकते हैं — शर्त सहित विकल्प",
        "BUY WITH CAUTION": "सावधानी के साथ खरीदें",
        "AVOID BUYING": "खरीदने से बचें",
        "VERIFY BEFORE BUYING": "खरीदने से पहले जांचें",
    },
}

_EXPLANATION_TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        "BUY — CONDITIONAL CHOICE": "Available validated data shows no allergy, dietary, or threshold concerns for the selected profile. Check the physical pack for recent formulation changes.",
        "BUY WITH CAUTION": "Nutritional or processing concerns were identified for your selected profile. Consider moderating portion size or choosing a lower-concern alternative.",
        "AVOID BUYING": "Credible ingredient or allergen evidence conflicts directly with your selected allergy or dietary restriction.",
        "VERIFY BEFORE BUYING": "Critical label information is missing, low-confidence from OCR, precautionary, or conflicting across sources. Inspect the physical packaging before buying.",
    },
    "kn": {
        "BUY — CONDITIONAL CHOICE": "ಲಭ್ಯವಿರುವ ಮಾಹಿತಿಯ ಪ್ರಕಾರ ಆಯ್ದ ಪ್ರೊಫೈಲ್‌ಗೆ ಯಾವುದೇ ಅಲರ್ಜಿ ಅಥವಾ ಆಹಾರ ಪದ್ಧತಿಯ ತೊಂದರೆ ಕಂಡುಬಂದಿಲ್ಲ. ಭೌತಿಕ ಪ್ಯಾಕ್ ಮೇಲಿನ ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.",
        "BUY WITH CAUTION": "ಆಯ್ದ ಪ್ರೊಫೈಲ್‌ಗೆ ಪೌಷ್ಟಿಕಾಂಶ ಅಥವಾ ಸಂಸ್ಕರಣೆಗೆ ಸಂಬಂಧಿಸಿದ ಅಂಶಗಳು ಕಂಡುಬಂದಿವೆ. ಸೇವನೆಯ ಪ್ರಮಾಣವನ್ನು ನಿಯಂತ್ರಿಸಿ ಅಥವಾ ಉತ್ತಮ ಪರ್ಯಾಯವನ್ನು ಪರಿಗಣಿಸಿ.",
        "AVOID BUYING": "ಈ ಉತ್ಪನ್ನದ ಘಟಕಗಳು ಅಥವಾ ಅಲರ್ಜಿ ಅಂಶಗಳು ನಿಮ್ಮ ಆಯ್ದ ಅಲರ್ಜಿ ಅಥವಾ ಆಹಾರ ನಿರ್ಬಂಧಗಳಿಗೆ ವಿರುದ್ಧವಾಗಿವೆ.",
        "VERIFY BEFORE BUYING": "ಪ್ರಮುಖ ಲೇಬಲ್ ಮಾಹಿತಿ ಅಪೂರ್ಣವಾಗಿದೆ, OCR ವಿಶ್ವಾಸಾರ್ಹತೆ ಕಡಿಮೆಯಿದೆ ಅಥವಾ ಮೂಲಗಳ ನಡುವೆ ವ್ಯತ್ಯಾಸವಿದೆ. ಖರೀದಿಸುವ ಮೊದಲು ಪ್ಯಾಕ್ ಪರಿಶೀಲಿಸಿ.",
    },
    "hi": {
        "BUY — CONDITIONAL CHOICE": "उपलब्ध मान्य जानकारी के अनुसार चुनी गई प्रोफ़ाइल के लिए कोई एलर्जी या आहार संबंधी चिंता नहीं मिली है। कृपया पैकेट पर ताज़ा सामग्री अवश्य जांचें।",
        "BUY WITH CAUTION": "आपकी प्रोफ़ाइल के लिए पोषण या प्रसंस्करण से जुड़ी चिंताएं पाई गई हैं। सीमित मात्रा में लें या बेहतर विकल्प चुनें।",
        "AVOID BUYING": "इस उत्पाद के तत्व या एलर्जन आपकी चुनी गई एलर्जी या आहार प्रतिबंध से सीधे टकराते हैं।",
        "VERIFY BEFORE BUYING": "महत्वपूर्ण लेबल जानकारी अधूरी है, OCR स्पष्ट नहीं है, या स्रोतों में अंतर है। खरीदने से पहले पैकेट की जांच करें।",
    },
}

_UI_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "estimate_disclaimer": "Personal Grocery Purchase Estimate — Not an Official Retailer Invoice",
        "complaint_disclaimer": "Internal SmartFood AI Complaint Dossier — Not automatically submitted to government authorities",
        "original_text_notice": "Original label text is preserved unmodified.",
    },
    "kn": {
        "estimate_disclaimer": "ವೈಯಕ್ತಿಕ ದಿನಸಿ ಖರೀದಿ ಅಂದಾಜು — ಅಧಿಕೃತ ಅಂಗಡಿ ಬಿಲ್ ಅಲ್ಲ",
        "complaint_disclaimer": "ಆಂತರಿಕ ಸ್ಮಾರ್ಟ್‌ಫುಡ್ AI ದೂರು ದಾಖಲೆ — ಸರ್ಕಾರಿ ಪ್ರಾಧಿಕಾರಗಳಿಗೆ ಸ್ವಯಂಚಾಲಿತವಾಗಿ ಸಲ್ಲಿಸಲಾಗಿಲ್ಲ",
        "original_text_notice": "ಮೂಲ ಲೇಬಲ್ ಪಠ್ಯವನ್ನು ಬದಲಾವಣೆಯಿಲ್ಲದೆ ಉಳಿಸಲಾಗಿದೆ.",
    },
    "hi": {
        "estimate_disclaimer": "व्यक्तिगत किराना खरीद अनुमान — आधिकारिक विक्रेता बिल नहीं",
        "complaint_disclaimer": "आंतरिक स्मार्टफूड AI शिकायत दस्तावेज़ — सरकारी प्राधिकरणों को स्वतः सबमिट नहीं किया गया",
        "original_text_notice": "मूल लेबल पाठ बिना बदलाव के सुरक्षित रखा गया है।",
    },
}


def normalize_lang(lang: str | None) -> str:
    code = (lang or "en").strip().lower()
    return code if code in SUPPORTED_LANGUAGES else "en"


def get_i18n_bundle(lang: str | None) -> dict[str, Any]:
    code = normalize_lang(lang)
    return {
        "language": code,
        "supported_languages": list(SUPPORTED_LANGUAGES),
        "verdicts": _VERDICT_TRANSLATIONS[code],
        "explanations": _EXPLANATION_TRANSLATIONS[code],
        "notices": _UI_STRINGS[code],
    }


def localize_recommendation(rec: dict[str, Any], lang: str | None) -> dict[str, Any]:
    """Attach translated verdict/explanation alongside canonical English values without altering raw label text."""
    code = normalize_lang(lang)
    verdict = rec.get("verdict", "")
    localized = dict(rec)
    localized["localization"] = {
        "language": code,
        "is_translated": code != "en",
        "original_label_text_preserved": True,
        "localized_verdict": _VERDICT_TRANSLATIONS[code].get(verdict, verdict),
        "localized_explanation": _EXPLANATION_TRANSLATIONS[code].get(verdict, rec.get("simple_explanation", "")),
        "notice": _UI_STRINGS[code]["original_text_notice"],
    }
    return localized
