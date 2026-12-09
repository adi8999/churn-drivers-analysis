-- ============================================================================
-- 01_schema_and_views.sql
-- 3NF Normalized Relational Schema, Composite Indexes & Window-Function Views
-- ============================================================================

-- 1. Staging Table Indexes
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


-- 2. Normalized 3NF Relational Tables (Populated from Staging)
DROP TABLE IF EXISTS fact_risk_scores;
DROP TABLE IF EXISTS fact_subscriptions;
DROP TABLE IF EXISTS dim_customers;

CREATE TABLE dim_customers (
    customer_id TEXT PRIMARY KEY,
    gender TEXT,
    senior_citizen TEXT,
    partner TEXT,
    dependents TEXT,
    country TEXT,
    state TEXT,
    city TEXT,
    zip_code INTEGER
);

INSERT INTO dim_customers (
    customer_id, gender, senior_citizen, partner, dependents, country, state, city, zip_code
)
SELECT
    customer_id, gender, senior_citizen, partner, dependents, country, state, city, zip_code
FROM customers_scored;

CREATE TABLE fact_subscriptions (
    customer_id TEXT PRIMARY KEY,
    tenure_months INTEGER NOT NULL,
    contract TEXT NOT NULL,
    payment_method TEXT NOT NULL,
    paperless_billing TEXT,
    phone_service TEXT,
    multiple_lines TEXT,
    internet_service TEXT,
    online_security TEXT,
    online_backup TEXT,
    device_protection TEXT,
    tech_support TEXT,
    streaming_tv TEXT,
    streaming_movies TEXT,
    monthly_charges REAL NOT NULL,
    total_charges REAL NOT NULL,
    churn_value INTEGER NOT NULL,
    churn_reason TEXT,
    FOREIGN KEY (customer_id) REFERENCES dim_customers (customer_id)
);

INSERT INTO fact_subscriptions (
    customer_id, tenure_months, contract, payment_method, paperless_billing,
    phone_service, multiple_lines, internet_service, online_security, online_backup,
    device_protection, tech_support, streaming_tv, streaming_movies,
    monthly_charges, total_charges, churn_value, churn_reason
)
SELECT
    customer_id, tenure_months, contract, payment_method, paperless_billing,
    phone_service, multiple_lines, internet_service, online_security, online_backup,
    device_protection, tech_support, streaming_tv, streaming_movies,
    monthly_charges, total_charges, churn_value, churn_reason
FROM customers_scored;

CREATE INDEX idx_fact_sub_churn_contract
    ON fact_subscriptions (churn_value, contract, payment_method);

CREATE TABLE fact_risk_scores (
    customer_id TEXT PRIMARY KEY,
    churn_risk_prob REAL NOT NULL,
    churn_risk_tier TEXT NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES dim_customers (customer_id)
);

INSERT INTO fact_risk_scores (customer_id, churn_risk_prob, churn_risk_tier)
SELECT customer_id, churn_risk_prob, churn_risk_tier
FROM customers_scored;

CREATE INDEX idx_fact_risk_tier_prob
    ON fact_risk_scores (churn_risk_tier, churn_risk_prob DESC);


-- 3. Executive KPI Summary View (Multi-Table JOIN across Normalized Facts)
DROP VIEW IF EXISTS vw_executive_kpis;
CREATE VIEW vw_executive_kpis AS
SELECT
    COUNT(*) AS total_customers,
    SUM(s.churn_value) AS churned_customers,
    ROUND(100.0 * AVG(s.churn_value), 2) AS churn_rate_pct,
    ROUND(SUM(CASE WHEN s.churn_value = 1 THEN s.monthly_charges ELSE 0 END), 2) AS monthly_revenue_lost,
    ROUND(12.0 * SUM(CASE WHEN s.churn_value = 1 THEN s.monthly_charges ELSE 0 END), 2) AS annualized_revenue_lost,
    SUM(CASE WHEN s.churn_value = 0 AND r.churn_risk_tier = 'High' THEN 1 ELSE 0 END) AS active_high_risk_users,
    ROUND(SUM(CASE WHEN s.churn_value = 0 AND r.churn_risk_tier = 'High' THEN s.monthly_charges ELSE 0 END), 2) AS active_revenue_at_risk,
    ROUND(12.0 * SUM(CASE WHEN s.churn_value = 0 AND r.churn_risk_tier = 'High' THEN s.monthly_charges ELSE 0 END), 2) AS annualized_revenue_at_risk
FROM fact_subscriptions AS s
INNER JOIN fact_risk_scores AS r
    ON s.customer_id = r.customer_id;


-- 4. Segment Revenue Leakage & Pareto Concentration View (JOIN + CTE + Window Functions)
DROP VIEW IF EXISTS vw_segment_leakage;
CREATE VIEW vw_segment_leakage AS
WITH segment_rollup AS (
    SELECT
        s.contract,
        s.payment_method,
        COUNT(*) AS total_customers,
        SUM(s.churn_value) AS churned_customers,
        ROUND(100.0 * AVG(s.churn_value), 2) AS churn_rate_pct,
        ROUND(SUM(CASE WHEN s.churn_value = 1 THEN s.monthly_charges ELSE 0 END), 2) AS monthly_revenue_lost,
        SUM(CASE WHEN s.churn_value = 0 AND r.churn_risk_tier = 'High' THEN 1 ELSE 0 END) AS active_high_risk_users,
        ROUND(SUM(CASE WHEN s.churn_value = 0 AND r.churn_risk_tier = 'High' THEN s.monthly_charges ELSE 0 END), 2) AS active_revenue_at_risk
    FROM fact_subscriptions AS s
    INNER JOIN fact_risk_scores AS r
        ON s.customer_id = r.customer_id
    GROUP BY s.contract, s.payment_method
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


-- 5. Priority Active High-Risk Watchlist View (3-Table JOIN + Window Ranking)
DROP VIEW IF EXISTS vw_priority_watchlist;
CREATE VIEW vw_priority_watchlist AS
SELECT
    c.customer_id,
    c.city,
    c.senior_citizen,
    c.dependents,
    s.contract,
    s.payment_method,
    s.internet_service,
    s.tech_support,
    s.online_security,
    s.tenure_months,
    ROUND(s.monthly_charges, 2) AS monthly_charges,
    ROUND(100.0 * r.churn_risk_prob, 2) AS churn_risk_pct,
    DENSE_RANK() OVER (
        PARTITION BY s.contract
        ORDER BY r.churn_risk_prob DESC, s.monthly_charges DESC
    ) AS contract_priority_rank,
    ROUND(
        100.0 * PERCENT_RANK() OVER (ORDER BY s.monthly_charges),
        1
    ) AS spend_percentile,
    CASE
        WHEN s.payment_method = 'Electronic check' AND s.contract = 'Month-to-month'
            THEN '1-Yr Contract + $5 Auto-Pay Credit'
        WHEN s.internet_service = 'Fiber optic' AND s.tech_support = 'No'
            THEN 'Free Tech Support + Speed Check'
        WHEN s.contract = 'Month-to-month'
            THEN '1-Yr Upgrade Loyalty Discount'
        WHEN s.payment_method = 'Electronic check'
            THEN 'Auto-Pay Migration ($5/mo Credit)'
        ELSE 'Proactive Account Check-In'
    END AS recommended_playbook
FROM dim_customers AS c
INNER JOIN fact_subscriptions AS s
    ON c.customer_id = s.customer_id
INNER JOIN fact_risk_scores AS r
    ON c.customer_id = r.customer_id
WHERE s.churn_value = 0
  AND r.churn_risk_tier = 'High'
ORDER BY r.churn_risk_prob DESC, s.monthly_charges DESC;
