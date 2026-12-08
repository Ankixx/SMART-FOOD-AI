# Purchase recommendation rules (the main feature)

Verdicts:
- `BUY — CONDITIONAL CHOICE`: reliable, sufficient data and no screening concerns for the selected profile (explain conditions clearly; never imply an unconditional safety guarantee).
- `BUY WITH CAUTION`: nutritional or dietary concerns found; explain them clearly and suggest considerations or verified alternatives.
- `AVOID BUYING`: credible ingredient or allergen evidence conflicts with the user's allergy or dietary restriction.
- `VERIFY BEFORE BUYING`: key information is missing, unreliable, low-confidence OCR, or conflicting across sources.

Every result includes: verdict, simple explanation, main concerns, relevant measurements, personalized reasons, missing information, suggested next action, and alternatives only when reliable comparable data exists.
Inputs: validated nutrition, ingredients, additives, allergens, health conditions, dietary restrictions, goals, NOVA class, nutritional quality prediction, data completeness, and reliability.
Never give an unsupported positive recommendation or unconditional safety guarantee.
Comparison must not rank products on incompatible units/bases or incomplete data.
The AI food assistant must answer strictly from real analysis data and retain a local deterministic fallback when external AI is unavailable.
