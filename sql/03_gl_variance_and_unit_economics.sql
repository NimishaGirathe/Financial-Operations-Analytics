-- 03_gl_variance_and_unit_economics.sql
-- Query A: FY2024 Oracle Fusion GL Actual vs Budget Variance Summary.
-- Query B: Segment Unit Economics (LTV, CAC, LTV:CAC, Gross Margin %, CAC Payback).

-- PART A: FY24_GL_VARIANCE
WITH fy24_pivot AS (
    SELECT
        account_code,
        account_name,
        ROUND(SUM(CASE WHEN scenario = 'Actual' THEN amount ELSE 0 END), 2) AS fy24_actual,
        ROUND(SUM(CASE WHEN scenario = 'Budget' THEN amount ELSE 0 END), 2) AS fy24_budget
    FROM fact_gl_actuals_vs_budget
    WHERE year = 'FY24'
    GROUP BY account_code, account_name
)
SELECT
    account_code,
    account_name,
    fy24_actual,
    fy24_budget,
    ROUND(fy24_actual - fy24_budget, 2) AS variance_amt,
    ROUND((fy24_actual - fy24_budget) * 100.0 / NULLIF(ABS(fy24_budget), 0), 2) AS variance_pct,
    CASE
        WHEN account_code LIKE '4%' AND fy24_actual >= fy24_budget THEN 'Favorable'
        WHEN account_code LIKE '4%' AND fy24_actual < fy24_budget THEN 'Unfavorable'
        WHEN (account_code LIKE '5%' OR account_code LIKE '6%') AND fy24_actual <= fy24_budget THEN 'Favorable'
        ELSE 'Unfavorable'
    END AS variance_status
FROM fy24_pivot
ORDER BY account_code;
