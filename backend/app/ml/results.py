"""Evaluation chart data from stored artifacts and database aggregates."""
import csv
import json
from collections import Counter
from sqlalchemy import func, select
from app.db.models import Recommendation, RecommendationRuleVersion
from app.ml.governance import artifacts_root, inventory


def results(db):
    charts = []
    items = inventory()

    def bars(key, title, rows, unit="Count"):
        charts.append(dict(key=key, title=title, kind="bar", unit=unit, rows=rows))

    for metric in ["accuracy", "macro_precision", "macro_recall", "macro_f1"]:
        bars(
            metric,
            metric.replace("_", " ").title(),
            [
                dict(label=f"{x['model_name']} {x['version_tag']}", value=100 * x["metrics"][metric])
                for x in items
                if x["metrics"] and metric in x["metrics"]
            ],
            "Percent",
        )

    for x in items:
        name = x["model_name"]
        m = x["metrics"] or {}
        charts.append(
            dict(
                key=f"{name}_confusion",
                title=f"{name} confusion matrix",
                kind="matrix",
                labels=m.get("labels", []),
                matrix=m.get("confusion_matrix", []),
                unit="Rows actual, columns predicted",
            )
        )
        bars(
            f"{name}_classes",
            f"{name} class distribution",
            [
                dict(label=f"{split} {label}", value=value)
                for split, counts in (x["class_distribution"] or {}).items()
                for label, value in counts.items()
            ],
        )
        bars(
            f"{name}_splits",
            f"{name} training and testing split",
            [
                dict(label=k, value=v)
                for k, v in (x["splits"] or {}).items()
                if k in {"train_rows", "val_rows", "test_rows"}
            ],
        )

    categories = Counter()
    dataset_path = artifacts_root() / "datasets/openfoodfacts_clean.csv"
    if dataset_path.exists():
        with dataset_path.open(encoding="utf8", newline="") as f:
            categories.update(r["category_query"] for r in csv.DictReader(f) if r.get("category_query"))
    bars("categories", "Food category distribution", [dict(label=k, value=v) for k, v in sorted(categories.items())])

    verdict_counts = {
        getattr(v, "value", v): n
        for v, n in db.execute(select(Recommendation.verdict, func.count()).group_by(Recommendation.verdict))
    }
    if verdict_counts:
        ordered_verdicts = [
            "BUY — CONDITIONAL CHOICE",
            "BUY WITH CAUTION",
            "AVOID BUYING",
            "VERIFY BEFORE BUYING",
        ]
        verdict_rows = [dict(label=v, value=verdict_counts.get(v, 0)) for v in ordered_verdicts]
        for k, n in verdict_counts.items():
            if k not in ordered_verdicts:
                verdict_rows.append(dict(label=k, value=n))
    else:
        verdict_rows = []
    bars("verdicts", "Recorded recommendation verdicts", verdict_rows)

    bars(
        "rule_status",
        "Rule version status",
        [
            dict(label="Active" if v else "Inactive", value=n)
            for v, n in db.execute(
                select(RecommendationRuleVersion.is_active, func.count()).group_by(RecommendationRuleVersion.is_active)
            )
        ],
    )

    rule_rows = db.scalars(
        select(RecommendationRuleVersion).order_by(RecommendationRuleVersion.created_at.asc())
    ).all()
    rule_cat_counts = Counter(
        (r.rules_config or {}).get("category", "uncategorized") for r in rule_rows
    )
    bars(
        "rule_categories",
        "Rule category distribution",
        [dict(label=k, value=v) for k, v in sorted(rule_cat_counts.items())],
    )
    bars(
        "rule_version_history",
        "Rule version history",
        [
            dict(
                label=f"{r.version_tag} ({'Active' if r.is_active else 'Inactive'})",
                value=idx + 1,
            )
            for idx, r in enumerate(rule_rows)
        ],
        "Sequence",
    )

    bars("confidence", "Measured model confidence", [])

    test_path = artifacts_root().parent.parent / "docs/results/testing/test_results.json"
    test = json.loads(test_path.read_text("utf8")) if test_path.exists() else {}
    bars("automated_tests", "Recorded automated tests", test.get("rows", []))

    bars(
        "version_history",
        "Model version accuracy",
        [
            dict(label=f"{x['model_name']} {x['version_tag']}", value=100 * x["metrics"]["accuracy"])
            for x in items
            if x["metrics"] and "accuracy" in x["metrics"]
        ],
        "Percent",
    )
    return dict(charts=charts, testing=test)
