# Churn-Drivers-Analysis

[![Churn Analytics CI](https://github.com/adi8999/churn-drivers-analysis/actions/workflows/ci.yml/badge.svg)](https://github.com/adi8999/churn-drivers-analysis/actions/workflows/ci.yml)
[![Live Dashboard](https://img.shields.io/badge/Live_Dashboard-GitHub_Pages-E11D48?logo=github)](https://adi8999.github.io/churn-drivers-analysis/dashboard.html)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](requirements.txt)
[![SQLite Indexed Views](https://img.shields.io/badge/SQL-CTEs_%26_Window_Functions-003B57?logo=sqlite&logoColor=white)](sql/01_schema_and_views.sql)

End-to-end customer churn, revenue leakage, and retention lift analysis across **`7,043` telecom accounts** using **SQL (CTEs, Window Functions, Composite Indexes)**, **Python (`pandas`, `scipy`, `scikit-learn`)**, a **zero-backend interactive web dashboard (`dashboard.html`)**, and **Tableau Public**.

---

## Interactive Dashboards
- **Live Interactive Web Dashboard (GitHub Pages):** [Telco Customer Churn & Revenue Risk Dashboard](https://adi8999.github.io/churn-drivers-analysis/dashboard.html)
- **Live Tableau Public Dashboard:** [Telco Customer Churn & Risk Analysis](https://public.tableau.com/views/TelcoCustomerChurnRiskAnalysis/Dashboard1)

---

## Pipeline Architecture

```mermaid
flowchart LR
    A["Raw Excel (7,043 Rows)"] --> B["01_clean_and_audit.py (Schema Audit & Imputation)"]
    B --> C["SQLite churn.db (Composite Indexes & Window Views)"]
    C --> D["02_stats_and_risk.py (5-Fold CV Benchmark & Decile Lift)"]
    D --> E["model_diagnostics.json + customers_scored.csv"]
    E --> F["03_build_dashboard.py (Static Hydrated dashboard.html)"]
    F --> G["test_pipeline.py + GitHub Actions CI & Pages"]
```

---

## Key Metrics & Analytical Findings
- **Overall Churn Rate:** `26.54%` (`1,869 / 7,043` customers)
- **Monthly Revenue Lost (Churned Customers):** `$139,130.85/mo` (`$1,669,570.20` annualized)
- **Active High-Risk Customers:** `324` active accounts (calibrated churn probability $\ge 60\%$)
- **Active Monthly Revenue at Risk:** `$26,569.35/mo` (`$318,832.20` annualized)
- **Pareto Revenue Concentration (`vw_segment_leakage`):**
  - `Month-to-month × Electronic check` alone accounts for **`55.57%` (`$77,315.60/mo`)** of all lost recurring revenue; top 5 of 12 contract-payment segments account for **`91.05%`**.
  - `0–6 month` tenure cohort churns at **`52.94%`** (`41.9%` of all churned accounts; `$49,896.10/mo` lost).
- **Out-of-Sample Decile Lift Efficiency:**
  - **Top 10% (`Decile 1`)** achieves **`2.84×` lift** (`75.3%` churn rate vs. `26.54%` baseline).
  - Prioritizing outreach to just the **Top 20% highest-scored accounts** captures **`51.2%` of all churners** and **`56.5%` of total lost MRR**.
- **Effect Size Ranking (Cramér's V, all $p < 10^{-139}$):** `contract` (`0.4101`), `online_security` (`0.3474`), `tech_support` (`0.3429`), `internet_service` (`0.3225`), `payment_method` (`0.3034`).

### Stratified 5-Fold Cross-Validation Benchmark

| Classifier | ROC-AUC | PR-AUC | Brier Score | Precision @ 60% | 5-Fold CV Runtime | Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Logistic Regression (Collinearity-Free)** | **`0.8531`** | **`0.6640`** | **`0.1329`** | **`71.17%`** | **`~185 ms`** | **Deployed** |
| HistGradientBoosting | `0.8577` | `0.6748` | `0.1313` | `72.68%` | `~1,929 ms` | Benchmark |
| Random Forest | `0.8577` | `0.6734` | `0.1312` | `74.45%` | `~1,582 ms` | Benchmark |

*Selection Rationale:* Calibrated Logistic Regression matches tree ensembles within `0.0046` ROC-AUC while executing **~10–15× faster** and providing direct feature **Odds Ratios** (`contract_Two year OR = 0.277`, `online_security_Yes OR = 0.652`, `internet_service_Fiber optic OR = 1.545`) for operational CRM playbooks.

---

## Dashboard Features ([dashboard.html](dashboard.html))
- **KPI Cards with Annualized ARR:** Overall Churn Rate, Monthly Revenue Lost, Active High-Risk Users, and Active Revenue at Risk.
- **Multi-Chart Cross-Filtering:** Click any bar in **Contract Churn**, **Payment Churn**, or **Tenure Cliff (Cohort)** to filter KPIs, companion charts, Top Stated Churn Reasons, the ROI Simulator, and the Watchlist.
- **Outreach Efficiency & Model Benchmark Row:** Displays the 10-bucket out-of-sample **Decile Lift & Cumulative MRR Capture** curve alongside the **5-Fold CV Classifier Benchmark** table.
- **Service-Bundle Stickiness:** Compares Fiber Optic and DSL churn across `No Security / Support`, `One Add-On`, and `Both Security & Support`.
- **What-If Retention ROI Simulator:** Interactive sliders for Expected Save Rate (`%`) and Monthly Incentive (`$/mo`) to project retained customers, net MRR saved, annual ARR impact, and campaign ROI.
- **Actionable High-Risk Watchlist with Campaign Filter:** Instant search (`Customer ID` or risk driver), **Playbook campaign dropdown filter**, and one-click **Export Campaign CSV**.

---

## Repository Structure
- `run_pipeline.py` — Unified CLI orchestrator executing data audit, modeling, SQL views, dashboard build, and tests with step-by-step timing.
- `dashboard.html` & `index.html` — Standalone zero-backend interactive dashboard and GitHub Pages root redirect.
- `notebooks/`
  - `01_clean_and_audit.py` — Excel ingestion, snake_case standardization, primary-key audit, and missing-charge imputation.
  - `02_stats_and_risk.py` — Chi-Square + Cramér's V, 3-model 5-fold CV benchmark, decile lift table, collinearity-free Odds Ratios, and SQLite view builder.
  - `03_build_dashboard.py` — Aggregates segment slices and hydrates `dashboard.html`.
- `sql/`
  - `01_schema_and_views.sql` — Unique & composite analytical indexes plus `vw_executive_kpis`, `vw_segment_leakage` (Pareto window functions), and `vw_priority_watchlist` (`DENSE_RANK` + `PERCENT_RANK`).
  - `02_churn_drivers.sql` — Ad-hoc analytical queries across contract, tenure, payment method, and churn reasons.
- `tests/test_pipeline.py` — Automated data-quality, SQL index/view, model benchmark, decile lift, and HTML hydration assertions.
- `.github/workflows/ci.yml` — GitHub Actions CI running `python run_pipeline.py` on every push and pull request.

---

## Quickstart (Single Command)
```bash
pip install -r requirements.txt
python3 run_pipeline.py
```
Then open `dashboard.html` in a browser (or run `python3 -m http.server 8765` and visit `http://localhost:8765/dashboard.html`).
