"""ReportLab PDF generator for SmartFood AI food analysis reports."""

from datetime import datetime
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    safe = escape(str(text)) if text is not None else "Unavailable"
    return Paragraph(safe, style)


def generate_complaint_pdf(complaint) -> bytes:
    """Export the internal dossier with customer-visible fields only."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=complaint.ticket_code)
    styles = getSampleStyleSheet()
    story = [_p("Internal complaint " + complaint.ticket_code, styles["Title"])]
    for label, value in (
        ("Status", complaint.status.value), ("Created", complaint.created_at.isoformat()),
        ("Product", complaint.product_name), ("Barcode", complaint.barcode),
        ("Brand", complaint.brand), ("Category", complaint.category),
        ("Description", complaint.description), ("Evidence images", len(complaint.evidence_paths or [])),
        ("Resolution", complaint.resolution_note),
    ):
        story.extend([_p(label, styles["Heading3"]), _p(value, styles["BodyText"])])
    doc.build(story)
    return buffer.getvalue()


def generate_analysis_report_pdf(
    report_payload: dict[str, Any],
    *,
    report_code: str,
    created_at: datetime,
) -> bytes:
    """Render a clean, college-prototype PDF analysis report from a SavedReport payload."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"SmartFood AI Report - {report_code}",
    )

    styles = getSampleStyleSheet()
    title_style = styles["Heading1"]
    h2_style = styles["Heading2"]
    body_style = styles["BodyText"]
    small_style = ParagraphStyle(
        "SmallDisclaimer",
        parent=styles["BodyText"],
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#475569"),
    )

    story: list[Any] = []
    product_name = report_payload.get("product_name") or "Unknown Product"
    language = report_payload.get("language") or "en"
    analysis_date = report_payload.get("analysis_date") or created_at.isoformat()
    data_source = report_payload.get("data_source") or "unavailable"

    story.append(_p("SmartFood AI — Food Analysis Report", title_style))
    story.append(Spacer(1, 4 * mm))

    meta_rows = [
        ["Report Code", report_code],
        ["Product Name", product_name],
        ["Analysis Date (UTC)", str(analysis_date)],
        ["Language", str(language)],
        ["Data Source", str(data_source)],
        [
            "Personal Health Info",
            "Included (with user consent)"
            if report_payload.get("included_health_profile")
            else "Excluded",
        ],
    ]
    meta_table = Table(meta_rows, colWidths=[45 * mm, 130 * mm])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#0F172A")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 5 * mm))

    # Ingredients
    story.append(_p("Ingredients", h2_style))
    ingredients_text = report_payload.get("ingredients_text")
    if ingredients_text:
        story.append(_p(ingredients_text, body_style))
    else:
        story.append(_p("Unavailable — ingredients were not provided or could not be extracted.", body_style))
    story.append(Spacer(1, 4 * mm))

    # Nutritional Values
    story.append(_p("Nutritional Values", h2_style))
    nutrients = report_payload.get("nutrients") or []
    if nutrients:
        nut_rows = [["Nutrient", "Value", "Status"]]
        for entry in nutrients:
            name = entry.get("name", "Unknown")
            val = entry.get("value")
            unit = entry.get("unit") or ""
            status_label = entry.get("status") or ("unavailable" if val is None else "provisional")
            display_val = f"{val} {unit}".strip() if val is not None else "Unavailable"
            nut_rows.append([str(name), display_val, str(status_label)])
        nut_table = Table(nut_rows, colWidths=[65 * mm, 55 * mm, 55 * mm])
        nut_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(nut_table)
    else:
        story.append(_p("Unavailable — no nutritional values recorded.", body_style))
    story.append(Spacer(1, 4 * mm))

    # Allergens & Additives
    story.append(_p("Allergens & Additive Concerns", h2_style))
    allergens = report_payload.get("allergens") or []
    if allergens:
        story.append(_p("Detected Allergens: " + ", ".join(str(a) for a in allergens), body_style))
    else:
        story.append(_p("Detected Allergens: None identified (or ingredients unavailable).", body_style))

    additives = report_payload.get("additives") or []
    if additives:
        for add in additives:
            if isinstance(add, dict):
                code = add.get("code") or ""
                name = add.get("name") or "Additive"
                purpose = add.get("purpose") or add.get("functional_class") or "Functional food additive"
                story.append(_p(f"• {code} {name}: {purpose}".strip(), body_style))
            else:
                story.append(_p(f"• {add}", body_style))
    else:
        story.append(_p("Additives: None identified (or ingredients unavailable).", body_style))
    story.append(Spacer(1, 4 * mm))

    # ML Predictions
    story.append(_p("ML Predictions", h2_style))
    ml_data = report_payload.get("ml_predictions") or {}
    nova_class = ml_data.get("nova_class")
    nova_conf = ml_data.get("nova_confidence")
    nut_grade = ml_data.get("nutrition_grade")
    grade_conf = ml_data.get("grade_confidence")
    nova_str = (
        f"NOVA {nova_class}" + (f" (confidence: {nova_conf:.2f})" if isinstance(nova_conf, (int, float)) else "")
        if nova_class is not None
        else "Unavailable"
    )
    grade_str = (
        f"Grade {nut_grade}" + (f" (confidence: {grade_conf:.2f})" if isinstance(grade_conf, (int, float)) else "")
        if nut_grade is not None
        else "Unavailable"
    )
    story.append(_p(f"NOVA Processing Group: {nova_str}", body_style))
    story.append(_p(f"Nutrition Grade Estimate: {grade_str}", body_style))
    story.append(Spacer(1, 4 * mm))

    # Recommendations
    story.append(_p("Recommendation", h2_style))
    rec = report_payload.get("recommendation") or {}
    if rec:
        story.append(_p(f"Verdict: {rec.get('verdict') or 'Unavailable'}", body_style))
        if rec.get("explanation"):
            story.append(_p(f"Explanation: {rec['explanation']}", body_style))
        concerns = rec.get("main_concerns") or []
        if concerns:
            story.append(_p("Main Concerns: " + "; ".join(str(c) for c in concerns), body_style))
        if rec.get("suggested_next_action"):
            story.append(_p(f"Suggested Action: {rec['suggested_next_action']}", body_style))
    else:
        story.append(_p("Unavailable — no recommendation generated for this analysis.", body_style))
    story.append(Spacer(1, 6 * mm))

    # Disclaimers
    story.append(_p("Prototype & Medical Disclaimers", h2_style))
    story.append(
        _p(
            "1. Academic Prototype Notice: SmartFood AI is a student AI & ML prototype for informational food label "
            "analysis. Extracted OCR values may be provisional and should be verified against the physical package.",
            small_style,
        )
    )
    story.append(
        _p(
            "2. Not Medical or Safety Certification: ML predictions (NOVA class, nutrition grade) and verdicts are "
            "automated estimates, not official medical, nutritional, or food-safety certifications.",
            small_style,
        )
    )
    story.append(
        _p(
            "3. Consult a Professional: Always consult a qualified healthcare professional or registered dietitian "
            "before making medical or allergy-critical dietary decisions.",
            small_style,
        )
    )

    doc.build(story)
    return buffer.getvalue()
