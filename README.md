# churn-drivers-analysis
Customer churn and subscription driver analysis using SQL, Python, and BI dashboards.
# Telco Customer Churn & Risk Analysis

End-to-end customer churn and revenue risk analysis using **SQL**, **Python (`pandas`, `scipy`, `scikit-learn`)**, and **Tableau Public** to identify high-risk customer segments and quantify monthly recurring revenue exposure.

## Interactive Dashboard
- **Live Interactive Web Dashboard (GitHub Pages):** [Telco Customer Churn & Revenue Risk Dashboard](https://adi8999.github.io/churn-drivers-analysis/dashboard.html)
- **Live Tableau Public Dashboard:** [Telco Customer Churn & Risk Analysis](https://public.tableau.com/views/TelcoCustomerChurnRiskAnalysis/Dashboard1)

## Key Metrics & Findings
- **Overall Churn Rate:** `26.54%`
- **Monthly Revenue Lost (Churned Customers):** `$139,130.85`
- **Active High-Risk Customers:** `316`
- **Active Monthly Revenue at Risk:** `$25,297.75`
- **Top Subscription & Payment Drivers:** Month-to-month contracts show elevated churn (`42.71%`, `$120,847.10/mo` lost) alongside electronic check payments (`45.29%` churn).

## Repository Structure
- `dashboard.html` — Standalone interactive dashboard (KPIs, Contract/Payment/Tenure cross-filtering, Top Churn Reasons, and High-Risk Watchlist).
- `notebooks/` — Data auditing, cleaning, statistical significance testing (`scipy.stats`), churn risk scoring (`scikit-learn`), and dashboard generation (`03_build_dashboard.py`).
- `sql/` — SQL queries (`02_churn_drivers.sql` and supporting queries) analyzing churn rates, contract/payment segments, and revenue exposure.
- `README.md` — Project overview, KPIs, architecture notes, and dashboard link.

## Workflow & Tools Used
- **Data Processing & Modeling:** Python (`pandas`, `numpy`, `scipy`, `scikit-learn`)
- **Querying & Data Analysis:** SQL (`PostgreSQL` / `SQLite`)
- **Visualization & Reporting:** Tableau Public
