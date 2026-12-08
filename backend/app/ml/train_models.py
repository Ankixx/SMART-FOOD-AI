"""Train and honestly evaluate NOVA (TF-IDF + LogReg) and Nutrition Grade (Random Forest) models."""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline

NUTRITION_FEATURES = [
    "energy_kcal_100g",
    "fat_100g",
    "saturated_fat_100g",
    "carbs_100g",
    "sugars_100g",
    "fibre_100g",
    "proteins_100g",
    "salt_100g",
    "sodium_100g",
]


def _stratified_group_split(
    df: pd.DataFrame, target_col: str, group_col: str
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split into ~70% train / 15% val / 15% test with zero group overlap across splits."""
    sgkf_outer = StratifiedGroupKFold(n_splits=6, shuffle=True, random_state=42)
    train_val_idx, test_idx = next(sgkf_outer.split(df, df[target_col], df[group_col]))
    train_val_df = df.iloc[train_val_idx].reset_index(drop=True)
    test_df = df.iloc[test_idx].reset_index(drop=True)

    sgkf_inner = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
    train_idx, val_idx = next(
        sgkf_inner.split(train_val_df, train_val_df[target_col], train_val_df[group_col])
    )
    train_df = train_val_df.iloc[train_idx].reset_index(drop=True)
    val_df = train_val_df.iloc[val_idx].reset_index(drop=True)
    return train_df, val_df, test_df


def _evaluate_classifier(model: Pipeline, X_test: Any, y_test: pd.Series, labels: list[Any]) -> dict[str, Any]:
    y_pred = model.predict(X_test)
    report_dict = classification_report(
        y_test, y_pred, labels=labels, output_dict=True, zero_division=0
    )
    cm = confusion_matrix(y_test, y_pred, labels=labels).tolist()
    return {
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "macro_precision": round(float(precision_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        "macro_recall": round(float(recall_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
        "labels": [str(lb) for lb in labels],
        "confusion_matrix": cm,
        "classification_report": report_dict,
    }


def train_nova_model(df: pd.DataFrame, artifacts_dir: Path, version_tag: str) -> dict[str, Any]:
    """Train TF-IDF + Logistic Regression for NOVA 1-4 classification."""
    nova_df = df.dropna(subset=["nova_group", "ingredients_text"]).copy()
    nova_df["ingredients_norm"] = nova_df["ingredients_text"].astype(str).str.strip().str.lower()
    nova_df = nova_df[nova_df["ingredients_norm"].str.len() >= 6]
    # Deduplicate exact identical ingredient texts to avoid leakage & inflate-bias
    nova_df = nova_df.drop_duplicates(subset=["ingredients_norm"]).reset_index(drop=True)
    nova_df["nova_group"] = nova_df["nova_group"].astype(int)

    train_df, val_df, test_df = _stratified_group_split(nova_df, "nova_group", "ingredients_norm")

    best_c = 1.0
    best_val_f1 = -1.0
    for c_val in (0.5, 1.0, 2.5, 5.0):
        candidate = Pipeline(
            [
                (
                    "tfidf",
                    TfidfVectorizer(
                        ngram_range=(1, 2),
                        min_df=2,
                        max_features=12000,
                        sublinear_tf=True,
                    ),
                ),
                (
                    "clf",
                    LogisticRegression(
                        C=c_val,
                        max_iter=2000,
                        class_weight="balanced",
                        random_state=42,
                    ),
                ),
            ]
        )
        candidate.fit(train_df["ingredients_norm"], train_df["nova_group"])
        val_pred = candidate.predict(val_df["ingredients_norm"])
        val_f1 = f1_score(val_df["nova_group"], val_pred, average="macro", zero_division=0)
        if val_f1 > best_val_f1:
            best_val_f1 = float(val_f1)
            best_c = c_val

    # Fit winning hyperparameter cleanly on train + val before final untouched test evaluation
    train_full_df = pd.concat([train_df, val_df], ignore_index=True)
    final_model = Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    min_df=2,
                    max_features=12000,
                    sublinear_tf=True,
                ),
            ),
            (
                "clf",
                LogisticRegression(
                    C=best_c,
                    max_iter=2000,
                    class_weight="balanced",
                    random_state=42,
                ),
            ),
        ]
    )
    final_model.fit(train_full_df["ingredients_norm"], train_full_df["nova_group"])

    labels = [1, 2, 3, 4]
    test_metrics = _evaluate_classifier(final_model, test_df["ingredients_norm"], test_df["nova_group"], labels)

    overlap_ingredients = len(
        set(train_full_df["ingredients_norm"]).intersection(set(test_df["ingredients_norm"]))
    )
    overlap_codes = len(set(train_full_df["code"]).intersection(set(test_df["code"])))

    model_dir = artifacts_dir / "models" / "nova_tfidf_logreg" / version_tag
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = model_dir / "model.joblib"
    joblib.dump(final_model, model_path)

    report = {
        "model_name": "nova_tfidf_logreg",
        "version_tag": version_tag,
        "algorithm": "TF-IDF (1-2 ngrams) + Balanced Logistic Regression",
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "best_C": best_c,
        "validation_macro_f1": round(best_val_f1, 4),
        "splits": {
            "train_rows": int(len(train_df)),
            "val_rows": int(len(val_df)),
            "test_rows": int(len(test_df)),
            "total_deduplicated_rows": int(len(nova_df)),
        },
        "class_distribution": {
            "train_val": train_full_df["nova_group"].value_counts().sort_index().to_dict(),
            "test": test_df["nova_group"].value_counts().sort_index().to_dict(),
        },
        "leakage_checks": {
            "overlap_codes_train_test": overlap_codes,
            "overlap_ingredients_train_test": overlap_ingredients,
        },
        "test_metrics": test_metrics,
        "artifact_path": str(model_path),
        "is_official_certification": False,
    }
    (model_dir / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def train_nutrition_grade_model(df: pd.DataFrame, artifacts_dir: Path, version_tag: str) -> dict[str, Any]:
    """Train Random Forest for Nutritional Quality Grade (A-E) classification."""
    grade_df = df.dropna(subset=["nutriscore_grade"]).copy()
    grade_df["nutriscore_grade"] = grade_df["nutriscore_grade"].astype(str).str.upper().str.strip()
    grade_df = grade_df[grade_df["nutriscore_grade"].isin(["A", "B", "C", "D", "E"])]

    # Require at least 4 available nutrients so empty rows are never trained on
    available_counts = grade_df[NUTRITION_FEATURES].notna().sum(axis=1)
    grade_df = grade_df[available_counts >= 4].copy()
    grade_df["group_key"] = grade_df["signature"].fillna(grade_df["code"].astype(str))
    grade_df = grade_df.drop_duplicates(subset=["group_key"]).reset_index(drop=True)

    train_df, val_df, test_df = _stratified_group_split(grade_df, "nutriscore_grade", "group_key")

    best_params = {"n_estimators": 200, "max_depth": 16}
    best_val_f1 = -1.0
    for n_est in (150, 300):
        for max_d in (12, 20, None):
            candidate = Pipeline(
                [
                    ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
                    (
                        "clf",
                        RandomForestClassifier(
                            n_estimators=n_est,
                            max_depth=max_d,
                            class_weight="balanced_subsample",
                            random_state=42,
                            n_jobs=-1,
                        ),
                    ),
                ]
            )
            candidate.fit(train_df[NUTRITION_FEATURES], train_df["nutriscore_grade"])
            val_pred = candidate.predict(val_df[NUTRITION_FEATURES])
            val_f1 = f1_score(val_df["nutriscore_grade"], val_pred, average="macro", zero_division=0)
            if val_f1 > best_val_f1:
                best_val_f1 = float(val_f1)
                best_params = {"n_estimators": n_est, "max_depth": max_d}

    train_full_df = pd.concat([train_df, val_df], ignore_index=True)
    final_model = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
            (
                "clf",
                RandomForestClassifier(
                    n_estimators=best_params["n_estimators"],
                    max_depth=best_params["max_depth"],
                    class_weight="balanced_subsample",
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    final_model.fit(train_full_df[NUTRITION_FEATURES], train_full_df["nutriscore_grade"])

    labels = ["A", "B", "C", "D", "E"]
    test_metrics = _evaluate_classifier(
        final_model, test_df[NUTRITION_FEATURES], test_df["nutriscore_grade"], labels
    )

    overlap_groups = len(set(train_full_df["group_key"]).intersection(set(test_df["group_key"])))
    overlap_codes = len(set(train_full_df["code"]).intersection(set(test_df["code"])))

    model_dir = artifacts_dir / "models" / "nutrition_rf" / version_tag
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = model_dir / "model.joblib"
    joblib.dump(final_model, model_path)

    rf_step = final_model.named_steps["clf"]
    imputer_step = final_model.named_steps["imputer"]
    indicator_names = (
        [f"missing_{NUTRITION_FEATURES[idx]}" for idx in imputer_step.indicator_.features_]
        if imputer_step.indicator_ is not None
        else []
    )
    all_feature_names = NUTRITION_FEATURES + indicator_names
    importances = {
        name: round(float(val), 4)
        for name, val in zip(all_feature_names, rf_step.feature_importances_)
    }

    report = {
        "model_name": "nutrition_rf",
        "version_tag": version_tag,
        "algorithm": "MedianImputer(add_indicator=True) + Balanced RandomForestClassifier",
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "best_params": best_params,
        "validation_macro_f1": round(best_val_f1, 4),
        "splits": {
            "train_rows": int(len(train_df)),
            "val_rows": int(len(val_df)),
            "test_rows": int(len(test_df)),
            "total_deduplicated_rows": int(len(grade_df)),
        },
        "class_distribution": {
            "train_val": train_full_df["nutriscore_grade"].value_counts().sort_index().to_dict(),
            "test": test_df["nutriscore_grade"].value_counts().sort_index().to_dict(),
        },
        "leakage_checks": {
            "overlap_codes_train_test": overlap_codes,
            "overlap_groups_train_test": overlap_groups,
        },
        "feature_importances": importances,
        "test_metrics": test_metrics,
        "artifact_path": str(model_path),
        "is_official_certification": False,
    }
    (model_dir / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def run_training_pipeline(dataset_csv: Path, artifacts_dir: Path, version_tag: str = "v1.0.0") -> dict[str, Any]:
    from app.ml.model_registry import register_model_version

    df = pd.read_csv(dataset_csv)
    nova_report = train_nova_model(df, artifacts_dir, version_tag)
    nutrition_report = train_nutrition_grade_model(df, artifacts_dir, version_tag)

    manifest_path = dataset_csv.parent / "dataset_manifest.json"
    dataset_source = "Open Food Facts API v2 (ODbL v1.0)"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        dataset_source = f"{manifest.get('source')} [{manifest.get('license')}]"

    register_model_version(
        artifacts_dir=artifacts_dir,
        model_name="nova_tfidf_logreg",
        version_tag=version_tag,
        artifact_path=nova_report["artifact_path"],
        dataset_source=dataset_source,
        metrics=nova_report["test_metrics"],
        activate=True,
    )
    register_model_version(
        artifacts_dir=artifacts_dir,
        model_name="nutrition_rf",
        version_tag=version_tag,
        artifact_path=nutrition_report["artifact_path"],
        dataset_source=dataset_source,
        metrics=nutrition_report["test_metrics"],
        activate=True,
    )
    return {"nova": nova_report, "nutrition_grade": nutrition_report}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2] / "ml_artifacts"
    csv_file = root / "datasets" / "openfoodfacts_clean.csv"
    summary = run_training_pipeline(csv_file, root, version_tag="v1.0.0")
    print(json.dumps(summary, indent=2))
