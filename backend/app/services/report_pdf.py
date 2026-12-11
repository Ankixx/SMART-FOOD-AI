"""ReportLab PDF generator for SmartFood AI food analysis reports."""

from datetime import datetime
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    safe = escape(str(text)) if text is not None else "Unavailable"
    return Paragraph(safe, style)


def _nutrient_charts(report_payload: dict[str, Any]) -> list[Any]:
    comparison = report_payload.get("comparison") or {}
    products = comparison.get("products") or []
    charts: list[Any] = []

    if len(products) >= 2 and comparison.get("ranking_status") != "refused_incompatible_or_incomplete":
        bases = {item.get("nutrition_basis") for item in products}
        if len(bases) == 1:
            for key, unit in (("energy_kcal", "kcal"), ("total_sugars_g", "g"), ("saturated_fat_g", "g"), ("sodium_mg", "mg")):
                values = [((item.get("metrics") or {}).get(key)) for item in products]
                units = [((item.get("metric_units") or {}).get(key) or unit) for item in products]
                if not values or any(not isinstance(value, (int, float)) for value in values) or len(set(units)) != 1:
                    continue
                charts.append(
                    _bar_chart(
                        f"{key.replace('_', ' ').title()} ({units[0]})",
                        [str(item.get("name") or f"Product {index + 1}") for index, item in enumerate(products)],
                        [float(value) for value in values],
                        styles,
                    )
                )
            return charts

    nutrient_items = report_payload.get("nutrients") or []
    for item in nutrient_items:
        if not isinstance(item, dict) or not isinstance(item.get("value"), (int, float)):
            continue
        label = str(item.get("name") or "Nutrient").replace("_", " ").title()
        unit = item.get("unit") or ""
        charts.append(
            _bar_chart(
                f"{label} ({unit})" if unit else label,
                [str(report_payload.get("product_name") or "Product")],
                [float(item["value"])],
                styles,
            )
        )
        if len(charts) >= 4:
            break
    return charts


def _bar_chart(title: str, labels: list[str], values: list[float], styles: Any) -> Drawing:
    drawing = Drawing(178 * mm, 60 * mm)
    drawing.add(String(0, 55 * mm, title, fontName="Helvetica-Bold", fontSize=8.5))
    chart = VerticalBarChart()
    chart.x = 28
    chart.y = 12
    chart.width = 148 * mm
    chart.height = 43 * mm
    chart.data = [values]
    chart.categoryAxis.categoryNames = labels
    chart.categoryAxis.labels.fontName = "Helvetica"
    chart.categoryAxis.labels.fontSize = 7
    chart.valueAxis.valueMin = 0
    maximum = max(values, default=0.0)
    chart.valueAxis.valueMax = maximum * 1.15 if maximum > 0 else 1
    chart.valueAxis.valueStep = chart.valueAxis.valueMax / 4
    chart.valueAxis.labels.fontSize = 7
    chart.bars[0].fillColor = colors.HexColor("#0F766E")
    drawing.add(chart)
    return drawing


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

    product_info = report_payload.get("product_information") or {}
    if product_info:
        story.append(_p("Product Details", h2_style))
        for label, key in (
            ("Brand", "brand"),
            ("Barcode", "barcode"),
            ("Category", "category"),
            ("Nutrition Basis", "nutrition_basis"),
        ):
            if product_info.get(key) is not None:
                story.append(_p(f"{label}: {product_info[key]}", body_style))
        story.append(Spacer(1, 4 * mm))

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

    story.append(_p("Nutrient Charts", h2_style))
    charts = _nutrient_charts(report_payload)
    if charts:
        story.append(_p("Bars show recorded label amounts only; they are not daily-value or health-score percentages.", small_style))
        for chart in charts:
            story.append(chart)
            story.append(Spacer(1, 2 * mm))
    else:
        story.append(_p("Charts unavailable because comparable measured values were not recorded.", body_style))
    story.append(Spacer(1, 4 * mm))

    comparison = report_payload.get("comparison") or {}
    compared = comparison.get("products") or []
    if compared:
        story.append(_p("Side-by-Side Product Comparison", h2_style))
        if comparison.get("conclusion"):
            story.append(_p(comparison["conclusion"], body_style))
        refusal_reasons = comparison.get("refusal_reasons") or []
        for reason in refusal_reasons:
            story.append(_p(f"Comparison limitation: {reason}", small_style))

        headers = ["Nutrient"]
        headers.extend(str(item.get("name") or f"Product {index + 1}") for index, item in enumerate(compared))
        comparison_rows = [headers]
        for key in ("energy_kcal", "carbs_g", "total_sugars_g", "added_sugars_g", "total_fat_g", "saturated_fat_g", "trans_fat_g", "protein_g", "fibre_g", "sodium_mg", "salt_g"):
            values = [key.replace("_", " ").title()]
            for item in compared:
                value = ((item.get("metrics") or {}).get(key))
                unit = ((item.get("metric_units") or {}).get(key)) or ""
                values.append(f"{value} {unit}".strip() if value is not None else "Unavailable")
            comparison_rows.append(values)
        widths = [35 * mm] + [140 * mm / len(compared)] * len(compared)
        comparison_table = Table(comparison_rows, colWidths=widths, repeatRows=1, splitByRow=1)
        comparison_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 7),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(comparison_table)
        for item in compared:
            story.append(Spacer(1, 2 * mm))
            story.append(_p(f"{item.get('name') or 'Product'} — basis: {item.get('nutrition_basis') or 'unavailable'}; data completeness: {item.get('completeness_ratio') if item.get('completeness_ratio') is not None else 'unavailable'}", small_style))
            if item.get("ingredients_text"):
                story.append(_p("Ingredients: " + str(item["ingredients_text"]), small_style))
            if item.get("explicit_allergens"):
                story.append(_p("Declared allergens: " + ", ".join(str(value) for value in item["explicit_allergens"]), small_style))
            if item.get("precautionary_allergens"):
                story.append(_p("Precautionary allergens: " + ", ".join(str(value) for value in item["precautionary_allergens"]), small_style))
            if item.get("additives"):
                names = [str(add.get("name") or add.get("code") or "Additive") if isinstance(add, dict) else str(add) for add in item["additives"]]
                story.append(_p("Additives: " + ", ".join(names), small_style))
            if item.get("sources"):
                source_data = item["sources"]
                if isinstance(source_data, dict):
                    source_text = "; ".join(f"{key}: {value}" for key, value in source_data.items())
                else:
                    source_text = str(source_data)
                story.append(_p("Information source: " + source_text, small_style))
        story.append(Spacer(1, 4 * mm))

    # Allergens & Additives
    story.append(_p("Allergens & Additive Concerns", h2_style))
    explicit_allergens = report_payload.get("explicit_allergens") or []
    precautionary_allergens = report_payload.get("precautionary_allergens") or []
    allergens = report_payload.get("allergens") or []
    if explicit_allergens:
        story.append(_p("Declared allergens: " + ", ".join(str(a) for a in explicit_allergens), body_style))
    if precautionary_allergens:
        story.append(_p("Precautionary cross-contact statements: " + ", ".join(str(a) for a in precautionary_allergens), body_style))
    if not explicit_allergens and not precautionary_allergens and allergens:
        story.append(_p("Allergen notes: " + ", ".join(str(a) for a in allergens), body_style))
    elif not explicit_allergens and not precautionary_allergens:
        story.append(_p("No allergen declarations were recorded. This does not confirm the product is allergen-free.", body_style))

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

    family_analysis = report_payload.get("family_analysis") or {}
    if family_analysis:
        story.append(_p("Family Suitability", h2_style))
        story.append(_p(f"Overall verdict: {family_analysis.get('overall_verdict') or 'Unavailable'}", body_style))
        if family_analysis.get("overall_summary"):
            story.append(_p(family_analysis["overall_summary"], body_style))
        for item in family_analysis.get("profiles") or []:
            if not isinstance(item, dict):
                continue
            story.append(_p(f"{item.get('profile_label') or 'Profile'} — {item.get('verdict') or 'Unavailable'}", styles["Heading3"]))
            if item.get("simple_explanation"):
                story.append(_p(item["simple_explanation"], body_style))
            for concern in item.get("allergy_concerns") or []:
                if isinstance(concern, dict) and concern.get("reason"):
                    story.append(_p("Allergy warning: " + str(concern["reason"]), small_style))
            for conflict in item.get("dietary_conflicts") or []:
                if isinstance(conflict, dict):
                    reasons = conflict.get("reasons") or []
                    if reasons:
                        story.append(_p(f"Dietary conflict ({conflict.get('preference') or 'preference'}): " + "; ".join(str(reason) for reason in reasons), small_style))
            for reason in item.get("main_reasons") or []:
                story.append(_p("• " + str(reason), small_style))
        story.append(Spacer(1, 4 * mm))

    alternatives = report_payload.get("healthier_alternatives") or []
    if alternatives:
        story.append(_p("Healthier Alternatives", h2_style))
        for item in alternatives:
            story.append(_p(f"{item.get('name') or 'Product'}" + (f" — {item['brand']}" if item.get("brand") else ""), styles["Heading3"]))
            if item.get("reasons"):
                story.append(_p("Reasons: " + "; ".join(str(reason) for reason in item["reasons"]), body_style))
            details = [
                f"Category: {item.get('category')}" if item.get("category") else None,
                f"Basis: {item.get('nutrition_basis')}" if item.get("nutrition_basis") else None,
                f"Estimated grade: {item.get('nutrition_grade')}" if item.get("nutrition_grade") else None,
                f"NOVA: {item.get('nova_class')}" if item.get("nova_class") is not None else None,
                f"Source: {item.get('source')}" if item.get("source") else None,
            ]
            detail_text = "; ".join(value for value in details if value)
            if detail_text:
                story.append(_p(detail_text, small_style))
        story.append(Spacer(1, 4 * mm))

    sources = report_payload.get("information_sources")
    if sources:
        source_items = sources if isinstance(sources, list) else [sources]
        story.append(_p("Information Sources", h2_style))
        story.append(_p("; ".join(str(item) for item in source_items), body_style))
    limitations = report_payload.get("data_limitations") or []
    if limitations:
        story.append(_p("Data Sources & Limitations", h2_style))
        for limitation in limitations:
            story.append(_p("• " + str(limitation), small_style))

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
