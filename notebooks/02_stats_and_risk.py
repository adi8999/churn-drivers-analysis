import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "processed" / "churn.db"
SCORED_CSV = BASE_DIR / "data" / "processed" / "customers_scored.csv"
DIAGNOSTICS_JSON = BASE_DIR / "data" / "processed" / "model_diagnostics.json"


def compute_cramers_v(ct: pd.DataFrame, chi2: float) -> float:
    """Compute bias-uncorrected Cramer's V effect size for a contingency table."""
    n = ct.to_numpy().sum()
    min_dim = min(ct.shape) - 1
    if n == 0 or min_dim <= 0:
        return 0.0
    return float(np.sqrt(chi2 / (n * min_dim)))


def build_pipeline(num_cols: list[str], cat_cols: list[str]) -> Pipeline:
    """Build preprocessing + logistic regression pipeline."""
    preprocessor = ColumnTransformer([
        ("num", StandardScaler(), num_cols),
        ("cat", OneHotEncoder(handle_unknown="ignore", drop="first"), cat_cols),
    ])
    return Pipeline([
        ("prep", preprocessor),
        ("clf", LogisticRegression(max_iter=2000, random_state=42)),
    ])


def main() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query("SELECT * FROM customers", conn)

    # 1. Chi-Square + Cramer's V effect size
    categorical_cols = [
        "contract",
        "payment_method",
        "internet_service",
        "tech_support",
        "online_security",
    ]
    chi_square_results = []
    print("--- Chi-Square & Effect Size (Cramer's V) vs churn_value ---")
    for col in categorical_cols:
        if col in df.columns:
            ct = pd.crosstab(df[col].fillna("Missing"), df["churn_value"])
            chi2, p_val, _, _ = chi2_contingency(ct)
            cramers_v = compute_cramers_v(ct, chi2)
            chi_square_results.append({
                "feature": col,
                "chi2": round(float(chi2), 2),
                "p_value": float(p_val),
                "cramers_v": round(cramers_v, 4),
            })

    chi_square_results.sort(key=lambda r: r["cramers_v"], reverse=True)
    for r in chi_square_results:
        print(
            f"{r['feature']:18s} | chi2={r['chi2']:8.2f} | "
            f"V={r['cramers_v']:.4f} | p={r['p_value']:.4e}"
        )

    # 2. Stratified 5-Fold Cross-Validation
    feature_cols = [
        c
        for c in [
            "tenure_months",
            "monthly_charges",
            "total_charges",
            "cltv",
            "contract",
            "payment_method",
            "internet_service",
            "tech_support",
            "online_security",
            "paperless_billing",
            "dependents",
            "senior_citizen",
        ]
        if c in df.columns
    ]

    num_cols = [c for c in feature_cols if pd.api.types.is_numeric_dtype(df[c])]
    cat_cols = [c for c in feature_cols if c not in num_cols]
    X = df[feature_cols]
    y = df["churn_value"].astype(int)

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_probs = cross_val_predict(
        build_pipeline(num_cols, cat_cols), X, y, cv=cv, method="predict_proba"
    )[:, 1]

    cv_metrics = {
        "n_samples": int(len(y)),
        "n_folds": 5,
        "roc_auc": round(float(roc_auc_score(y, cv_probs)), 4),
        "pr_auc": round(float(average_precision_score(y, cv_probs)), 4),
        "brier_score": round(float(brier_score_loss(y, cv_probs)), 4),
        "f1_at_050": round(float(f1_score(y, cv_probs >= 0.50)), 4),
        "precision_at_060": round(float(precision_score(y, cv_probs >= 0.60)), 4),
        "recall_at_060": round(float(recall_score(y, cv_probs >= 0.60)), 4),
    }

    print("\n--- Stratified 5-Fold CV Metrics ---")
    print(
        f"ROC-AUC: {cv_metrics['roc_auc']:.4f} | PR-AUC: {cv_metrics['pr_auc']:.4f} | "
        f"Brier: {cv_metrics['brier_score']:.4f} | F1@0.50: {cv_metrics['f1_at_050']:.4f} | "
        f"Precision@0.60: {cv_metrics['precision_at_060']:.4f}"
    )

    # 3. Fit Final Model for Scoring & Odds Ratios
    model = build_pipeline(num_cols, cat_cols)
    model.fit(X, y)

    df["churn_risk_prob"] = model.predict_proba(X)[:, 1]
    df["churn_risk_tier"] = pd.cut(
        df["churn_risk_prob"],
        bins=[-0.01, 0.30, 0.60, 1.01],
        labels=["Low", "Medium", "High"],
    )

    prep = model.named_steps["prep"]
    clf = model.named_steps["clf"]
    feature_names = prep.get_feature_names_out()
    coefs = clf.coef_[0]
    odds_ratios = []
    for raw_name, coef in zip(feature_names, coefs):
        clean_name = raw_name.replace("num__", "").replace("cat__", "")
        odds_ratios.append({
            "feature": clean_name,
            "coef": round(float(coef), 4),
            "odds_ratio": round(float(np.exp(coef)), 3),
        })

    odds_ratios_sorted = sorted(odds_ratios, key=lambda r: abs(r["coef"]), reverse=True)
    print("\n--- Top Driver Odds Ratios ---")
    for r in odds_ratios_sorted[:8]:
        direction = "Increases churn" if r["odds_ratio"] > 1 else "Reduces churn"
        print(f"{r['feature']:38s} | OR={r['odds_ratio']:6.3f} | {direction}")

    active_high_risk = df[(df["churn_value"] == 0) & (df["churn_risk_tier"] == "High")]
    churned_mask = df["churn_value"] == 1
    summary = {
        "total_customers": int(len(df)),
        "churned_customers": int(churned_mask.sum()),
        "churn_rate_pct": round(float(churned_mask.mean() * 100), 2),
        "monthly_revenue_lost": round(float(df.loc[churned_mask, "monthly_charges"].sum()), 2),
        "active_high_risk_users": int(len(active_high_risk)),
        "active_revenue_at_risk": round(float(active_high_risk["monthly_charges"].sum()), 2),
    }

    print("\n--- Active High-Risk Summary ---")
    print(f"Active High-Risk Customers: {summary['active_high_risk_users']}")
    print(f"Active High-Risk Monthly Revenue at Stake: ${summary['active_revenue_at_risk']:,.2f}")

    df.to_csv(SCORED_CSV, index=False)
    with sqlite3.connect(DB_PATH) as conn:
        df.to_sql("customers_scored", conn, if_exists="replace", index=False)

    diagnostics = {
        "summary": summary,
        "chi_square": chi_square_results,
        "cv_metrics": cv_metrics,
        "top_odds_ratios": odds_ratios_sorted[:12],
    }
    DIAGNOSTICS_JSON.write_text(json.dumps(diagnostics, indent=2), encoding="utf-8")
    print(f"Saved {SCORED_CSV}, table 'customers_scored', and {DIAGNOSTICS_JSON}")


if __name__ == "__main__":
    main()
