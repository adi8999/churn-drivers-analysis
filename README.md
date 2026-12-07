# Churn-Drivers-Analysis

End-to-end customer churn and revenue risk analysis on `7,043` telecom customers using **SQL**, **Python (`pandas`, `scipy`, `scikit-learn`)**, an **interactive web dashboard (`dashboard.html`)**, and **Tableau Public** to identify high-risk segments, quantify recurring revenue exposure, and recommend retention playbooks.

## Interactive Dashboards
- **Live Interactive Web Dashboard (GitHub Pages):** [Telco Customer Churn & Revenue Risk Dashboard](https://adi8999.github.io/churn-drivers-analysis/dashboard.html)
- **Live Tableau Public Dashboard:** [Telco Customer Churn & Risk Analysis](https://public.tableau.com/views/TelcoCustomerChurnRiskAnalysis/Dashboard1)

## Key Metrics & Findings
- **Overall Churn Rate:** `26.54%` (`1,869 / 7,043` customers)
- **Monthly Revenue Lost (Churned Customers):** `$139,130.85` (`$1.67M` annualized)
- **Active High-Risk Customers:** `317` (model probability $\ge 60\%$)
- **Active Monthly Revenue at Risk:** `$25,405.70` (`$304,868.40` annualized)
- **Top Subscription, Payment & Tenure Drivers:**
  - `Month-to-month` contracts: `42.71%` churn (`$120,847.10/mo` lost)
  - `Electronic check` payments: `45.29%` churn (`$84,288.75/mo` lost)
  - `0–6 month` tenure cohort: `52.94%` churn (`$49,896.10/mo` lost)
- **Model Validation (Stratified 5-Fold CV):** `ROC-AUC = 0.8547`, `PR-AUC = 0.6646`, `Precision@0.60 = 71.38%`, `F1@0.50 = 0.6131`, `Brier Score = 0.1323`
- **Effect Size Ranking (Cramér's V):** `contract` (`0.4101`), `online_security` (`0.3474`), `tech_support` (`0.3429`), `internet_service` (`0.3225`), `payment_method` (`0.3034`)

## Dashboard Features ([dashboard.html](dashboard.html))
- **KPI Cards with Annualized ARR:** Overall Churn Rate, Monthly Revenue Lost, Active High-Risk Users, and Active Revenue at Risk.
- **Multi-Chart Cross-Filtering:** Click any bar in **Contract Churn**, **Payment Churn**, or **Tenure Cliff (Cohort)** to dynamically filter KPIs, companion charts, Top Stated Churn Reasons, the ROI Simulator, and the Watchlist.
- **Service-Bundle Stickiness:** Compares Fiber Optic and DSL churn across `No Security / Support`, `One Add-On`, and `Both Security & Support`.
- **Model Validation & Effect Size Panel:** Surfaces 5-fold CV metrics and Cramér's V rankings directly in the dashboard.
- **What-If Retention ROI Simulator:** Interactive sliders for Expected Save Rate (`%`) and Monthly Incentive (`$/mo`) to project retained customers, net monthly MRR saved, annual ARR impact, and campaign ROI.
- **Actionable High-Risk Watchlist:** Filter-aware table of all `317` active high-risk accounts showing **Primary Risk Drivers**, **Recommended Playbook**, **Show All / Top 15** toggle, and **Export Filtered CSV**.
- **Executive Recommendations Strip:** Prioritized retention playbooks for the `0–6 month` onboarding cliff, `Electronic check` → Auto-Pay migration, and Security + Support bundling.

## Repository Structure
- `dashboard.html` & `index.html` — Standalone interactive dashboard and GitHub Pages root redirect.
- `notebooks/` — Data auditing (`01_clean_and_audit.py`), statistical testing + CV risk scoring (`02_stats_and_risk.py`), and dashboard generation (`03_build_dashboard.py`).
- `sql/` — SQL queries (`02_churn_drivers.sql`) analyzing churn rates, contract/payment/tenure segments, and revenue exposure.
- `data/` — Raw dataset (`Telco_customer_churn.xlsx`) and processed outputs (`telco_churn_clean.csv`, `customers_scored.csv`, `churn.db`, `model_diagnostics.json`).
- `tests/` — Data quality and pipeline assertions (`test_pipeline.py`).
- `requirements.txt` — Python dependencies for reproducible execution.

## How to Run Locally
```bash
pip install -r requirements.txt
python3 notebooks/01_clean_and_audit.py
python3 notebooks/02_stats_and_risk.py
python3 notebooks/03_build_dashboard.py
python3 -m unittest discover -s tests -v
```
Then open `dashboard.html` in a browser (or run `python3 -m http.server 8765` and visit `http://localhost:8765/dashboard.html`).

## Workflow & Tools Used
- **Data Processing & Modeling:** Python (`pandas`, `numpy`, `scipy`, `scikit-learn`)
- **Querying & Data Analysis:** SQL (`PostgreSQL` / `SQLite`)
- **Visualization & Reporting:** Interactive HTML/JS Dashboard & Tableau Public
