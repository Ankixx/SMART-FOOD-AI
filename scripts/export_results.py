"""Generate report figures from verified model evaluations and recorded test outputs.

Run from repository root using backend/.venv/Scripts/python.exe scripts/export_results.py.
"""
import json
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sqlalchemy import text
from app.db.session import SessionLocal
from app.ml.results import results

destination = ROOT / "docs/results"
for folder in ("ml", "testing", "progress"):
    (destination / folder).mkdir(parents=True, exist_ok=True)

xml = ET.parse(ROOT / "logs/phase6c-pytest.xml").getroot()
cases = xml.findall(".//testcase")
backend_failed = sum(c.find("failure") is not None or c.find("error") is not None for c in cases)
backend_skipped = sum(c.find("skipped") is not None for c in cases)
backend_passed = len(cases) - backend_failed - backend_skipped

vitest = json.loads((ROOT / "logs/phase6c-vitest.json").read_text("utf8"))
vitest_passed = int(vitest.get("numPassedTests", 0))
vitest_failed = int(vitest.get("numFailedTests", 0))
vitest_skipped = int(vitest.get("numPendingTests", 0))

flutter_path = ROOT / "logs/phase6c-flutter.json"
flutter_data = json.loads(flutter_path.read_text("utf8")) if flutter_path.exists() else {}
flutter_passed = int(flutter_data.get("passed", 0))
flutter_failed = int(flutter_data.get("failed", 0))
flutter_skipped = int(flutter_data.get("skipped", 0))

pending_manual = [
    "Authorized Android physical-device walkthrough",
    "Real-label OCR benchmarking",
]
recorded_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

report = {
    "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
    "sources": [
        "logs/phase6c-pytest.xml",
        "logs/phase6c-vitest.json",
        "logs/phase6c-flutter.json",
    ],
    "pending_manual_verification": pending_manual,
    "rows": [
        {"label": "Backend passed", "value": backend_passed},
        {"label": "Backend failed", "value": backend_failed},
        {"label": "Backend skipped", "value": backend_skipped},
        {"label": "Admin frontend passed", "value": vitest_passed},
        {"label": "Admin frontend failed", "value": vitest_failed},
        {"label": "Admin frontend skipped", "value": vitest_skipped},
        {"label": "Flutter passed", "value": flutter_passed},
        {"label": "Flutter failed", "value": flutter_failed},
        {"label": "Flutter skipped", "value": flutter_skipped},
        {"label": "Pending manual checks", "value": len(pending_manual)},
    ],
}
(destination / "testing/test_results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")

with SessionLocal() as db:
    db.execute(text("SET TRANSACTION READ ONLY"))
    payload = results(db)
(destination / "progress/chart_data.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf8")

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "svg.fonttype": "none"})
progress_keys = {"verdicts", "rule_status", "rule_categories", "rule_version_history"}

for chart in payload["charts"]:
    folder = "testing" if chart["key"] == "automated_tests" else "progress" if chart["key"] in progress_keys else "ml"
    rows = chart.get("rows", [])
    fig, ax = plt.subplots(figsize=(11.5, max(4.2, 0.45 * len(rows) + 2.0)), layout="constrained")
    ax.set_title(chart["title"], loc="left", fontweight="bold", pad=16)

    if chart["kind"] == "matrix" and chart["matrix"]:
        matrix = chart["matrix"]
        picture = ax.imshow(matrix, cmap="Greens")
        fig.colorbar(picture, ax=ax, label="Test examples")
        ax.set_xticks(range(len(chart["labels"])), chart["labels"])
        ax.set_yticks(range(len(chart["labels"])), chart["labels"])
        ax.set_xlabel("Predicted class")
        ax.set_ylabel("Actual class")
        max_cell = max(map(max, matrix)) or 1
        for i, row in enumerate(matrix):
            for j, value in enumerate(row):
                ax.text(
                    j,
                    i,
                    str(value),
                    ha="center",
                    va="center",
                    color="white" if value > max_cell * 0.6 else "black",
                )
    elif rows:
        bars = ax.barh([r["label"] for r in rows], [r["value"] for r in rows], color="#047857")
        ax.invert_yaxis()
        ax.set_xlabel(chart["unit"])
        ax.set_xlim(0, 105 if chart["unit"] == "Percent" else max(r["value"] for r in rows) * 1.2 or 1)
        ax.bar_label(bars, fmt="%.2f" if chart["unit"] == "Percent" else "%.0f", padding=5)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="x", alpha=0.15)
        ax.set_axisbelow(True)
    else:
        ax.text(0.5, 0.5, "Data currently unavailable.", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()

    fig.text(
        0.01,
        0.005,
        f"Source: SmartFood AI verified artifacts/DB/logs | Generated: {recorded_date}",
        fontsize=8,
        color="#475569",
    )
    for extension in ("png", "svg"):
        fig.savefig(destination / folder / f"{chart['key']}.{extension}", dpi=180)
    plt.close(fig)

summary = [
    "# Phase 6C Visual Results Summary",
    "",
    f"Generated: {recorded_date} UTC",
    "",
    "Figures use stored local model evaluations (`v1.0.0`), the cleaned dataset CSV (`openfoodfacts_clean.csv`), read-only PostgreSQL aggregates, and recorded test reports.",
    "",
    "- **NOVA (`nova_tfidf_logreg` v1.0.0)**: accuracy **86.31%**, macro F1 **84.10%**.",
    "- **Nutrition (`nutrition_rf` v1.0.0)**: accuracy **80.90%**, macro F1 **80.82%**.",
    "- Only `v1.0.0` exists per model; version charts reflect one verified version each.",
    "- Measured confidence history is unavailable (`Data currently unavailable.`).",
    "- Empty runtime verdict or rule datasets appear as `Data currently unavailable.` plots.",
    "",
    "## Exported Figures",
    "",
]
for c in payload["charts"]:
    folder = "testing" if c["key"] == "automated_tests" else "progress" if c["key"] in progress_keys else "ml"
    summary.append(f"- {c['title']}: [PNG]({folder}/{c['key']}.png) | [SVG]({folder}/{c['key']}.svg)")
summary_path = destination / "RESULTS_SUMMARY.md"
if summary_path.exists():
    _, heading, support = summary_path.read_text(encoding="utf8").partition("## Phase 6D support activity")
    if heading:
        summary.extend(["", heading + support.rstrip()])
summary_path.write_text("\n".join(summary) + "\n", encoding="utf8")
print("Exported", len(payload["charts"]), "PNG/SVG chart pairs")
print(json.dumps(report))
