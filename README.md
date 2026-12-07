# Churn-Drivers-Analysis
Customer churn and subscription driver analysis using SQL, Python, and BI dashboards.
# Telco Customer Churn & Risk Analysis

End-to-end customer churn and revenue risk analysis using **SQL**, **Python (`pandas`, `scipy`, `scikit-learn`)**, and **Tableau Public** to identify high-risk customer segments and quantify monthly recurring revenue exposure.

## Interactive Dashboard
- **Live Interactive Web Dashboard (GitHub Pages):** [Telco Customer Churn & Revenue Risk Dashboard](https://adi8999.github.io/churn-drivers-analysis/dashboard.html)
- **Live Tableau Public Dashboard:** [Telco Customer Churn & Risk Analysis](https://public.tableau.com/views/TelcoCustomerChurnRiskAnalysis/Dashboard1)

## Key Metrics & Findings
- **Overall Churn Rate:** `26.54%` (`1,869 / 7,043` customers)
- **Monthly Revenue Lost (Churned Customers):** `$139,130.85` (`$1.67M` annualized)
- **Active High-Risk Customers:** `317` (model probability $\ge 60\%$)
- **Active Monthly Revenue at Risk:** `$25,405.70` (`$304,868.40` annualized)
- **Top Subscription & Payment Drivers:** Month-to-month contracts show elevated churn (`42.71%`, `$120,847.10/mo` lost) alongside electronic check payments (`45.29%` churn, `$84,288.75/mo` lost) and `0–6 month` tenure (`52.94%` churn).
- **Model Validation (Stratified 5-Fold CV):** `ROC-AUC = 0.8547`, `PR-AUC = 0.6646`, `Precision@0.60 = 71.38%`, `Brier Score = 0.1323`.
- **Effect Size Ranking (Cramér's V):** `contract` (`0.4101`), `online_security` (`0.3474`), `tech_support` (`0.3429`), `internet_service` (`0.3225`), `payment_method` (`0.3034`).

## Repository Structure
- `dashboard.html` — Standalone interactive dashboard (KPIs, Contract/Payment/Tenure cross-filtering, Service-Bundle Stickiness, Model Diagnostics, Retention ROI Simulator, and Actionable High-Risk Watchlist).
- `notebooks/` — Data auditing (`01_clean_and_audit.py`), statistical testing + CV risk scoring (`02_stats_and_risk.py`), and dashboard generation (`03_build_dashboard.py`).
- `sql/` — SQL queries (`02_churn_drivers.sql`) analyzing churn rates, contract/payment/tenure segments, and revenue exposure.
- `tests/` — Data quality and pipeline assertions (`python3 -m unittest discover -s tests -v`).
- `requirements.txt` — Python dependencies for reproducible execution.
- `README.md` — Project overview, KPIs, architecture notes, and dashboard link.

## Workflow & Tools Used
- **Data Processing & Modeling:** Python (`pandas`, `numpy`, `scipy`, `scikit-learn`)
- **Querying & Data Analysis:** SQL (`PostgreSQL` / `SQLite`)
- **Visualization & Reporting:** Tableau Public
