-- 1. Churn & lost monthly revenue by contract type
SELECT
    contract,
    COUNT(*) AS total_customers,
    SUM(churn_value) AS churned_customers,
    ROUND(100.0 * AVG(churn_value), 2) AS churn_rate_pct,
    ROUND(SUM(CASE WHEN churn_value = 1 THEN monthly_charges ELSE 0 END), 2) AS monthly_revenue_lost,
    ROUND(AVG(cltv), 2) AS avg_cltv
FROM customers
GROUP BY contract
ORDER BY churn_rate_pct DESC;

-- 2. Churn & lost monthly revenue by tenure bucket
SELECT
    CASE
        WHEN tenure_months <= 6 THEN '01. 0-6 months'
        WHEN tenure_months <= 12 THEN '02. 7-12 months'
        WHEN tenure_months <= 24 THEN '03. 13-24 months'
        WHEN tenure_months <= 48 THEN '04. 25-48 months'
        ELSE '05. 49+ months'
    END AS tenure_bucket,
    COUNT(*) AS total_customers,
    SUM(churn_value) AS churned_customers,
    ROUND(100.0 * AVG(churn_value), 2) AS churn_rate_pct,
    ROUND(SUM(CASE WHEN churn_value = 1 THEN monthly_charges ELSE 0 END), 2) AS monthly_revenue_lost
FROM customers
GROUP BY tenure_bucket
ORDER BY tenure_bucket;

-- 3. Churn & lost monthly revenue by payment method
SELECT
    payment_method,
    COUNT(*) AS total_customers,
    SUM(churn_value) AS churned_customers,
    ROUND(100.0 * AVG(churn_value), 2) AS churn_rate_pct,
    ROUND(SUM(CASE WHEN churn_value = 1 THEN monthly_charges ELSE 0 END), 2) AS monthly_revenue_lost
FROM customers
GROUP BY payment_method
ORDER BY monthly_revenue_lost DESC;

-- 4. Top stated reasons among churned customers
SELECT
    churn_reason,
    COUNT(*) AS churned_customers,
    ROUND(100.0 * COUNT(*) / (SELECT SUM(churn_value) FROM customers), 2) AS share_of_churn_pct,
    ROUND(SUM(monthly_charges), 2) AS monthly_revenue_lost
FROM customers
WHERE churn_value = 1
GROUP BY churn_reason
ORDER BY churned_customers DESC
LIMIT 10;
