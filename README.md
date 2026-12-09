# Churn-Drivers-Analysis

[![Churn Analytics CI](https://github.com/adi8999/churn-drivers-analysis/actions/workflows/ci.yml/badge.svg)](https://github.com/adi8999/churn-drivers-analysis/actions/workflows/ci.yml)
[![Live Dashboard](https://img.shields.io/badge/Live_Dashboard-GitHub_Pages-E11D48?logo=github)](https://adi8999.github.io/churn-drivers-analysis/dashboard.html)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](requirements.txt)
[![3NF SQL & Window Views](https://img.shields.io/badge/SQL-3NF_JOINs_%26_Window_Functions-003B57?logo=sqlite&logoColor=white)](sql/01_schema_and_views.sql)

End-to-end customer churn, revenue leakage, and retention lift analysis across **`7,043` telecom accounts** using **3NF Relational SQL (Multi-Table JOINs, CTEs, Window Functions, Composite Indexes)**, **Python (`pandas`, `scipy`, `scikit-learn`)**, a **zero-backend interactive web dashboard (`dashboard.html`)**, and **Tableau Public**.

[![Telco Customer Churn & Revenue Risk Dashboard Preview](assets/dashboard_preview.svg)](https://adi8999.github.io/churn-drivers-analysis/dashboard.html)

---

## Interactive Dashboards
- **Live Interactive Web Dashboard (GitHub Pages):** [Telco Customer Churn & Revenue Risk Dashboard](https://adi8999.github.io/churn-drivers-analysis/dashboard.html)
- **Live Tableau Public Dashboard:** [Telco Customer Churn & Risk Analysis](https://public.tableau.com/views/TelcoCustomerChurnRiskAnalysis/Dashboard1)

---

## Pipeline Architecture

```mermaid
flowchart LR
    A["Raw Excel (7,043 Rows)"] --> B["01_clean_and_audit.py (Schema Audit & Imputation)"]
    B --> C["SQLite 3NF Tables (dim_customers, fact_subscriptions, fact_risk_scores)"]
    C --> D["02_stats_and_risk.py (Leakage-Free 5-Fold CV & Decile Lift)"]
    D --> E["Multi-Table JOIN Views + model_diagnostics.json"]
    E --> F["03_build_dashboard.py (dashboard.html + preview SVG)"]
    F --> G["test_pipeline.py + GitHub Actions CI & Pages"]
```

---

## Key Metrics & Analytical Findings
- **Overall Churn Rate:** `26.54%` (`1,869 / 7,043` customers)
- **Monthly Revenue Lost (Churned Customers):** `$139,130.85/mo` (`$1,669,570.20` annualized)
- **Active High-Risk Customers:** `328` active accounts (calibrated churn probability $\ge 60\%$)
- **Active Monthly Revenue at Risk:** `$26,906.35/mo` (`$322,876.20` annualized)
- **Pareto Revenue Concentration (`vw_segment_leakage`):**
  - `Month-to-month × Electronic check` alone accounts for **`55.57%` (`$77,315.60/mo`)** of all lost recurring revenue; top 5 of 12 contract-payment segments account for **`91.05%`**.
  - `0–6 month` tenure cohort churns at **`52.94%`** (`41.9%` of all churned accounts; `$49,896.10/mo` lost).
- **Out-of-Sample Decile Lift Efficiency:**
  - **Top 10% (`Decile 1`)** achieves **`2.84×` lift** (`75.3%` churn rate vs. `26.54%` baseline).
  - Prioritizing outreach to just the **Top 20% highest-scored accounts** captures **`50.9%` of all churners** and **`56.4%` of total lost MRR**.
- **Effect Size Ranking (Cramér's V, all $p < 10^{-139}$):** `contract` (`0.4101`), `online_security` (`0.3474`), `tech_support` (`0.3429`), `internet_service` (`0.3225`), `payment_method` (`0.3034`).

### Stratified 5-Fold Cross-Validation Benchmark (Leakage-Free)

| Classifier | ROC-AUC | PR-AUC | Brier Score | Precision @ 60% | 5-Fold CV Runtime | Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Logistic Regression (Calibrated Linear)** | **`0.8532`** | **`0.6648`** | **`0.1329`** | **`70.82%`** | **`~199 ms`** | **Deployed** |
| HistGradientBoosting | `0.8588` | `0.6793` | `0.1306` | `73.19%` | `~2,189 ms` | Benchmark |
| Random Forest | `0.8576` | `0.6770` | `0.1311` | `74.20%` | `~1,586 ms` | Benchmark |

*Selection Rationale:* Calibrated Logistic Regression comes within `0.0056` ROC-AUC of gradient-boosted trees while running **~11× faster** and providing direct feature **Odds Ratios** (`dependents_Yes OR = 0.245`, `contract_Two year OR = 0.278`, `online_security_Yes OR = 0.653`, `internet_service_Fiber optic OR = 1.544`) for explainable CRM playbooks.

---

## Methodology, Assumptions & Business Limitations
1. **Strict Target-Leakage & Multicollinearity Controls:**
   - Post-churn fields (`churn_label`, `churn_reason`, `churn_score`) and black-box synthetic estimates (`cltv`) are **excluded** from model predictors so every feature represents an observable pre-churn operational attribute available at scoring time.
   - `total_charges` is omitted from linear predictors because `total_charges ≈ tenure_months × monthly_charges`, eliminating suppressor distortion on tenure and monthly spend Odds Ratios.
2. **Cost-Sensitive Threshold Rationale (`60%` Cutoff):**
   - Rather than defaulting to a `50%` classification cutoff, the High-Risk tier uses `P(churn) ≥ 0.60` (`~71%` out-of-sample precision) to avoid subsidizing low-risk customers with unnecessary promotional credits. Campaign unit economics are parameterized dynamically via the **What-If Retention ROI Simulator**.
3. **Cross-Sectional Snapshot Limitation:**
   - The source dataset represents a single point-in-time cross-section (`N = 7,043`) without timestamped billing-failure logs, support-ticket escalation histories, or monthly usage deltas. In a production data warehouse, `fact_subscriptions` would be joined with longitudinal 30/60/90-day usage trends and payment-retry failure events to capture behavioral decay before cancellation.

---

## Repository Structure
- `run_pipeline.py` — Unified CLI orchestrator executing data audit, modeling, 3NF SQL tables/views, dashboard + SVG preview build, and automated tests.
- `dashboard.html` & `index.html` — Standalone zero-backend interactive dashboard and GitHub Pages root redirect.
- `assets/dashboard_preview.svg` — Auto-generated data-driven visual preview rendered in `README.md`.
- `notebooks/`
  - `01_clean_and_audit.py` — Excel ingestion, snake_case standardization, primary-key audit, and missing-charge imputation.
  - `02_stats_and_risk.py` — Chi-Square + Cramér's V, 3-model 5-fold CV benchmark, decile lift table, leakage-free Odds Ratios, and 3NF SQLite builder.
  - `03_build_dashboard.py` — Aggregates segment slices and hydrates `dashboard.html` + `assets/dashboard_preview.svg`.
- `sql/`
  - `01_schema_and_views.sql` — Normalized 3NF tables (`dim_customers`, `fact_subscriptions`, `fact_risk_scores`), composite indexes, and multi-table `INNER JOIN` window-function views (`vw_executive_kpis`, `vw_segment_leakage`, `vw_priority_watchlist`).
  - `02_churn_drivers.sql` — Ad-hoc analytical queries across contract, tenure, payment method, and churn reasons.
- `tests/test_pipeline.py` — Automated assertions verifying data quality, leakage-free features, 3NF multi-table parity, model benchmarks, decile lift, and HTML/SVG outputs.
- `.github/workflows/ci.yml` — GitHub Actions CI running `python run_pipeline.py` on every push and pull request.

---

## Quickstart (Single Command)
```bash
pip install -r requirements.txt
python3 run_pipeline.py
```
Then open `dashboard.html` in a browser (or run `python3 -m http.server 8765` and visit `http://localhost:8765/dashboard.html`).
