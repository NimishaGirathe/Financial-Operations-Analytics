-- 02_cohort_retention_and_ltv.sql
-- Monthly cohort retention matrix & cumulative LTV progression.
-- Uses explicit year*12 + month calendar arithmetic for cohort age indexing.

WITH customer_cohorts AS (
    SELECT
        customer_id,
        segment,
        cohort_month,
        CAST(SUBSTR(cohort_month, 1, 4) AS INTEGER) AS cohort_year,
        CAST(SUBSTR(cohort_month, 6, 2) AS INTEGER) AS cohort_mon
    FROM dim_customers
),
monthly_activity AS (
    SELECT
        m.customer_id,
        c.segment,
        c.cohort_month,
        m.year_month,
        (
            (CAST(SUBSTR(m.year_month, 1, 4) AS INTEGER) - c.cohort_year) * 12
            + (CAST(SUBSTR(m.year_month, 6, 2) AS INTEGER) - c.cohort_mon)
        ) AS cohort_age_months,
        m.ending_mrr,
        m.recognized_revenue,
        m.gross_profit
    FROM fact_mrr_movements m
    INNER JOIN customer_cohorts c
        ON m.customer_id = c.customer_id
    WHERE m.is_active = 1
),
cohort_sizes AS (
    SELECT
        cohort_month,
        COUNT(DISTINCT customer_id) AS initial_logos,
        ROUND(SUM(ending_mrr), 2) AS initial_mrr
    FROM monthly_activity
    WHERE cohort_age_months = 0
    GROUP BY cohort_month
),
cohort_rollup AS (
    SELECT
        a.cohort_month,
        a.cohort_age_months,
        COUNT(DISTINCT a.customer_id) AS retained_logos,
        ROUND(SUM(a.ending_mrr), 2) AS cohort_mrr,
        ROUND(SUM(a.recognized_revenue), 2) AS period_revenue,
        ROUND(SUM(a.gross_profit), 2) AS period_gross_profit
    FROM monthly_activity a
    GROUP BY a.cohort_month, a.cohort_age_months
)
SELECT
    r.cohort_month,
    r.cohort_age_months,
    s.initial_logos,
    r.retained_logos,
    ROUND(r.retained_logos * 100.0 / NULLIF(s.initial_logos, 0), 2) AS logo_retention_pct,
    s.initial_mrr,
    r.cohort_mrr,
    ROUND(r.cohort_mrr * 100.0 / NULLIF(s.initial_mrr, 0), 2) AS revenue_retention_pct,
    ROUND(
        SUM(r.period_gross_profit) OVER (
            PARTITION BY r.cohort_month
            ORDER BY r.cohort_age_months
        ) / NULLIF(s.initial_logos, 0),
        2
    ) AS cumulative_gp_per_logo
FROM cohort_rollup r
INNER JOIN cohort_sizes s
    ON r.cohort_month = s.cohort_month
ORDER BY r.cohort_month, r.cohort_age_months;
