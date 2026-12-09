import json
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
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
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "processed" / "churn.db"
SCORED_CSV = BASE_DIR / "data" / "processed" / "customers_scored.csv"
DIAGNOSTICS_JSON = BASE_DIR / "data" / "processed" / "model_diagnostics.json"
SCHEMA_SQL = BASE_DIR / "sql" / "01_schema_and_views.sql"


def compute_cramers_v(ct: pd.DataFrame, chi2: float) -> float:
    """Compute Cramer's V effect size for a contingency table."""
    n = ct.to_numpy().sum()
    min_dim = min(ct.shape) - 1
    if n == 0 or min_dim <= 0:
        return 0.0
    return float(np.sqrt(chi2 / (n * min_dim)))


def build_logreg_pipeline(num_cols: list[str], cat_cols: list[str]) -> Pipeline:
    """Calibrated, interpretable linear pipeline with drop='first' one-hot encoding."""
    preprocessor = ColumnTransformer([
        ("num", StandardScaler(), num_cols),
        ("cat", OneHotEncoder(handle_unknown="ignore", drop="first"), cat_cols),
    ])
    return Pipeline([
        ("prep", preprocessor),
        ("clf", LogisticRegression(max_iter=2000, C=1.0, random_state=42)),
    ])


def build_tree_pipeline(estimator, num_cols: list[str], cat_cols: list[str]) -> Pipeline:
    """Dense preprocessing pipeline for tree-based benchmark classifiers."""
    preprocessor = ColumnTransformer([
        ("num", "passthrough", num_cols),
        (
            "cat",
            OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1),
            cat_cols,
        ),
    ])
    return Pipeline([
        ("prep", preprocessor),
        ("clf", estimator),
    ])


def evaluate_cv(
    name: str,
    pipeline: Pipeline,
    X: pd.DataFrame,
    y: pd.Series,
    cv: StratifiedKFold,
) -> tuple[dict, np.ndarray]:
    """Run 5-fold stratified CV and return benchmark metrics + out-of-sample probabilities."""
    t0 = time.perf_counter()
    probs = cross_val_predict(pipeline, X, y, cv=cv, method="predict_proba")[:, 1]
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

    metrics = {
        "model": name,
        "roc_auc": round(float(roc_auc_score(y, probs)), 4),
        "pr_auc": round(float(average_precision_score(y, probs)), 4),
        "brier_score": round(float(brier_score_loss(y, probs)), 4),
        "f1_at_050": round(float(f1_score(y, probs >= 0.50)), 4),
        "precision_at_060": round(float(precision_score(y, probs >= 0.60)), 4),
        "recall_at_060": round(float(recall_score(y, probs >= 0.60)), 4),
        "cv_runtime_ms": elapsed_ms,
    }
    return metrics, probs


def compute_decile_lift(
    df: pd.DataFrame, cv_probs: np.ndarray, baseline_rate: float
) -> list[dict]:
    """Compute out-of-sample Decile Lift & Cumulative Gain table (Decile 1 = top 10% risk)."""
    eval_df = pd.DataFrame({
        "churn_value": df["churn_value"].astype(int).to_numpy(),
        "monthly_charges": df["monthly_charges"].astype(float).to_numpy(),
        "prob": cv_probs,
    }).sort_values("prob", ascending=False).reset_index(drop=True)

    eval_df["lost_mrr"] = np.where(eval_df["churn_value"] == 1, eval_df["monthly_charges"], 0.0)
    eval_df["decile"] = pd.qcut(eval_df.index, q=10, labels=list(range(1, 11))).astype(int)

    total_customers = len(eval_df)
    total_churners = int(eval_df["churn_value"].sum())
    total_lost_mrr = float(eval_df["lost_mrr"].sum())

    cum_customers = 0
    cum_churners = 0
    cum_lost_mrr = 0.0
    rows = []

    for decile, grp in eval_df.groupby("decile", sort=True):
        n_cust = int(len(grp))
        n_churn = int(grp["churn_value"].sum())
        decile_lost_mrr = float(grp["lost_mrr"].sum())
        decile_rate = (n_churn / n_cust) if n_cust > 0 else 0.0
        lift = (decile_rate / baseline_rate) if baseline_rate > 0 else 0.0

        cum_customers += n_cust
        cum_churners += n_churn
        cum_lost_mrr += decile_lost_mrr

        rows.append({
            "decile": int(decile),
            "customers": n_cust,
            "churners": n_churn,
            "churn_rate_pct": round(decile_rate * 100, 2),
            "lift": round(lift, 2),
            "cum_customers_pct": round((cum_customers / total_customers) * 100, 1),
            "cum_churn_captured_pct": round((cum_churners / total_churners) * 100, 1),
            "cum_rev_captured_pct": round((cum_lost_mrr / total_lost_mrr) * 100, 1),
        })
    return rows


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

    # 2. Leakage-free & collinearity-free feature selection:
    #    - Exclude post-hoc / synthetic fields (churn_score, churn_reason, cltv)
    #    - Exclude collinear total_charges (approx tenure_months * monthly_charges)
    feature_cols = [
        c
        for c in [
            "tenure_months",
            "monthly_charges",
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

    # 3. Multi-Model Stratified 5-Fold Cross-Validation Benchmark
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    candidates = [
        ("Logistic Regression", build_logreg_pipeline(num_cols, cat_cols)),
        (
            "HistGradientBoosting",
            build_tree_pipeline(
                HistGradientBoostingClassifier(
                    max_iter=150, learning_rate=0.06, max_depth=4, random_state=42
                ),
                num_cols,
                cat_cols,
            ),
        ),
        (
            "Random Forest",
            build_tree_pipeline(
                RandomForestClassifier(
                    n_estimators=200, max_depth=8, random_state=42, n_jobs=-1
                ),
                num_cols,
                cat_cols,
            ),
        ),
    ]

    benchmark_results = []
    logreg_cv_probs = None
    print("\n--- Stratified 5-Fold CV Model Benchmark ---")
    for name, pipe in candidates:
        metrics, probs = evaluate_cv(name, pipe, X, y, cv)
        benchmark_results.append(metrics)
        if name == "Logistic Regression":
            logreg_cv_probs = probs
        print(
            f"{name:22s} | ROC-AUC={metrics['roc_auc']:.4f} | PR-AUC={metrics['pr_auc']:.4f} | "
            f"Brier={metrics['brier_score']:.4f} | Prec@0.60={metrics['precision_at_060']:.4f} | "
            f"{metrics['cv_runtime_ms']:6.1f} ms"
        )

    cv_metrics = {
        "n_samples": int(len(y)),
        "n_folds": 5,
        "selected_model": "Logistic Regression",
        **{k: v for k, v in benchmark_results[0].items() if k != "model"},
    }

    # 4. Out-of-Sample Decile Lift & Capture Efficiency
    baseline_rate = float(y.mean())
    decile_lift = compute_decile_lift(df, logreg_cv_probs, baseline_rate)
    top2 = decile_lift[1]
    print(
        f"\n--- Decile Lift Efficiency ---\n"
        f"Top 10% (Decile 1) Lift: {decile_lift[0]['lift']:.2f}x ({decile_lift[0]['churn_rate_pct']:.1f}% churn) | "
        f"Top 20% captures {top2['cum_churn_captured_pct']:.1f}% of churners & {top2['cum_rev_captured_pct']:.1f}% of lost MRR"
    )

    # 5. Fit Final Calibrated Logistic Regression for Scoring & Clean Odds Ratios
    model = build_logreg_pipeline(num_cols, cat_cols)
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
    print("\n--- Top Driver Odds Ratios (Collinearity-Free) ---")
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

    # 6. Persist Scored Table, Apply Relational Indexes & Analytical SQL Views
    df.to_csv(SCORED_CSV, index=False)
    with sqlite3.connect(DB_PATH) as conn:
        df.to_sql("customers_scored", conn, if_exists="replace", index=False)
        if SCHEMA_SQL.exists():
            conn.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))

    diagnostics = {
        "summary": summary,
        "chi_square": chi_square_results,
        "cv_metrics": cv_metrics,
        "model_benchmark": benchmark_results,
        "decile_lift": decile_lift,
        "top_odds_ratios": odds_ratios_sorted[:12],
    }
    DIAGNOSTICS_JSON.write_text(json.dumps(diagnostics, indent=2), encoding="utf-8")
    print(f"Saved {SCORED_CSV}, indexed views in {DB_PATH}, and {DIAGNOSTICS_JSON}")


if __name__ == "__main__":
    main()
