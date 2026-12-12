"""Optional consented Gemini Vision fallback for difficult food label images."""

import base64
import json
import re
from typing import Any

import httpx

from app.core.config import get_settings

_GEMINI_PROMPT = """Extract ONLY clearly legible text and values from this food packaging image.
For a front-of-package image, prioritize the printed product name, brand, flavour/variant, and net quantity.
Return strict JSON with keys:
- product_name (string or null)
- brand (string or null)
- flavour (string or null)
- variant (string or null)
- quantity_text (string or null)
- nutrition_basis ("per_100g", "per_100ml", "per_serving", or null)
- ingredients_text (string or null)
- nutrition_text (string or null)
Do NOT guess or invent missing numbers or ingredients. Return null for anything unreadable."""


def extract_label_with_gemini_vision(
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
    user_consent: bool = False,
) -> dict[str, Any]:
    """Call Gemini Vision API ONLY when explicitly consented and configured in backend .env."""
    if not user_consent:
        return {
            "used": False,
            "status": "consent_not_granted",
            "reason": "External AI vision requires explicit user consent; falling back to local OCR.",
            "extracted": None,
        }

    settings = get_settings()
    if not settings.is_gemini_configured:
        return {
            "used": False,
            "status": "not_configured",
            "reason": "GEMINI_API_KEY or ENABLE_GEMINI_VISION is not enabled on backend; using local OCR.",
            "extracted": None,
        }

    b64_data = base64.b64encode(image_bytes).decode("ascii")
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": _GEMINI_PROMPT},
                    {"inline_data": {"mime_type": mime_type, "data": b64_data}},
                ]
            }
        ],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }

    try:
        with httpx.Client(timeout=18.0) as client:
            resp = client.post(url, params={"key": settings.gemini_api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        cleaned = re.sub(r"^```json\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
        parsed = json.loads(cleaned)
        return {
            "used": True,
            "status": "extracted",
            "reason": None,
            "extracted": parsed,
        }
    except Exception as exc:
        return {
            "used": False,
            "status": "vision_error_fallback_local_ocr",
            "reason": f"Gemini Vision call failed ({exc.__class__.__name__}); fell back to local OCR.",
            "extracted": None,
        }
