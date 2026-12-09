-- ============================================================================
-- 01_schema_and_views.sql
-- Relational indexing & analytical SQL views (CTEs + Window Functions)
-- ============================================================================

-- 1. Primary-Key Uniqueness & Composite Analytical Indexes
CREATE UNIQUE INDEX IF NOT EXISTS idx_customers_pk
    ON customers (customer_id);

CREATE INDEX IF NOT EXISTS idx_customers_churn_segment
    ON customers (churn_value, contract, payment_method);

CREATE INDEX IF NOT EXISTS idx_customers_tenure
    ON customers (tenure_months, churn_value);

CREATE UNIQUE INDEX IF NOT EXISTS idx_scored_pk
    ON customers_scored (customer_id);

CREATE INDEX IF NOT EXISTS idx_scored_active_risk
    ON customers_scored (churn_value, churn_risk_tier, churn_risk_prob DESC);


-- 2. Executive KPI Summary View
DROP VIEW IF EXISTS vw_executive_kpis;
CREATE VIEW vw_executive_kpis AS
SELECT
    COUNT(*) AS total_customers,
    SUM(churn_value) AS churned_customers,
    ROUND(100.0 * AVG(churn_value), 2) AS churn_rate_pct,
    ROUND(SUM(CASE WHEN churn_value = 1 THEN monthly_charges ELSE 0 END), 2) AS monthly_revenue_lost,
    ROUND(12.0 * SUM(CASE WHEN churn_value = 1 THEN monthly_charges ELSE 0 END), 2) AS annualized_revenue_lost,
    SUM(CASE WHEN churn_value = 0 AND churn_risk_tier = 'High' THEN 1 ELSE 0 END) AS active_high_risk_users,
    ROUND(SUM(CASE WHEN churn_value = 0 AND churn_risk_tier = 'High' THEN monthly_charges ELSE 0 END), 2) AS active_revenue_at_risk,
    ROUND(12.0 * SUM(CASE WHEN churn_value = 0 AND churn_risk_tier = 'High' THEN monthly_charges ELSE 0 END), 2) AS annualized_revenue_at_risk
FROM customers_scored;


-- 3. Segment Revenue Leakage & Pareto Concentration View (CTEs + Window Functions)
DROP VIEW IF EXISTS vw_segment_leakage;
CREATE VIEW vw_segment_leakage AS
WITH segment_rollup AS (
    SELECT
        contract,
        payment_method,
        COUNT(*) AS total_customers,
        SUM(churn_value) AS churned_customers,
        ROUND(100.0 * AVG(churn_value), 2) AS churn_rate_pct,
        ROUND(SUM(CASE WHEN churn_value = 1 THEN monthly_charges ELSE 0 END), 2) AS monthly_revenue_lost,
        SUM(CASE WHEN churn_value = 0 AND churn_risk_tier = 'High' THEN 1 ELSE 0 END) AS active_high_risk_users,
        ROUND(SUM(CASE WHEN churn_value = 0 AND churn_risk_tier = 'High' THEN monthly_charges ELSE 0 END), 2) AS active_revenue_at_risk
    FROM customers_scored
    GROUP BY contract, payment_method
)
SELECT
    RANK() OVER (ORDER BY monthly_revenue_lost DESC) AS leakage_rank,
    contract,
    payment_method,
    total_customers,
    churned_customers,
    churn_rate_pct,
    monthly_revenue_lost,
    ROUND(
        100.0 * monthly_revenue_lost / NULLIF(SUM(monthly_revenue_lost) OVER (), 0),
        2
    ) AS share_of_lost_mrr_pct,
    ROUND(
        100.0 * SUM(monthly_revenue_lost) OVER (
            ORDER BY monthly_revenue_lost DESC, contract, payment_method
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) / NULLIF(SUM(monthly_revenue_lost) OVER (), 0),
        2
    ) AS cumulative_lost_mrr_pct,
    active_high_risk_users,
    active_revenue_at_risk
FROM segment_rollup
ORDER BY leakage_rank;


-- 4. Priority Active High-Risk Watchlist View (Window Ranking + Playbook Assignment)
DROP VIEW IF EXISTS vw_priority_watchlist;
CREATE VIEW vw_priority_watchlist AS
SELECT
    customer_id,
    contract,
    payment_method,
    internet_service,
    tech_support,
    online_security,
    tenure_months,
    ROUND(monthly_charges, 2) AS monthly_charges,
    ROUND(100.0 * churn_risk_prob, 2) AS churn_risk_pct,
    DENSE_RANK() OVER (
        PARTITION BY contract
        ORDER BY churn_risk_prob DESC, monthly_charges DESC
    ) AS contract_priority_rank,
    ROUND(
        100.0 * PERCENT_RANK() OVER (ORDER BY monthly_charges),
        1
    ) AS spend_percentile,
    CASE
        WHEN payment_method = 'Electronic check' AND contract = 'Month-to-month'
            THEN '1-Yr Contract + $5 Auto-Pay Credit'
        WHEN internet_service = 'Fiber optic' AND tech_support = 'No'
            THEN 'Free Tech Support + Speed Check'
        WHEN contract = 'Month-to-month'
            THEN '1-Yr Upgrade Loyalty Discount'
        WHEN payment_method = 'Electronic check'
            THEN 'Auto-Pay Migration ($5/mo Credit)'
        ELSE 'Proactive Account Check-In'
    END AS recommended_playbook
FROM customers_scored
WHERE churn_value = 0
  AND churn_risk_tier = 'High'
ORDER BY churn_risk_prob DESC, monthly_charges DESC;
