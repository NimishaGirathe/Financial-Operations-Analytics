-- 01_mrr_waterfall_and_nrr.sql
-- Monthly SaaS MRR Waterfall Bridge, Net Revenue Retention (NRR),
-- Gross Revenue Retention (GRR), and Trailing 12-Month Compounded Retention.
-- Uses CTEs, window functions (LAG, SUM() OVER), and conditional aggregation.

WITH monthly_bridge AS (
    SELECT
        year_month,
        ROUND(SUM(opening_mrr), 2) AS opening_mrr,
        ROUND(SUM(new_mrr), 2) AS new_mrr,
        ROUND(SUM(expansion_mrr), 2) AS expansion_mrr,
        ROUND(SUM(contraction_mrr), 2) AS contraction_mrr,
        ROUND(SUM(churned_mrr), 2) AS churned_mrr,
        ROUND(SUM(ending_mrr), 2) AS ending_mrr,
        ROUND(SUM(recognized_revenue), 2) AS recognized_revenue,
        ROUND(SUM(gross_profit), 2) AS gross_profit,
        SUM(is_active) AS active_accounts
    FROM fact_mrr_movements
    GROUP BY year_month
),
retention_ratios AS (
    SELECT
        year_month,
        opening_mrr,
        new_mrr,
        expansion_mrr,
        contraction_mrr,
        churned_mrr,
        ROUND(new_mrr + expansion_mrr - contraction_mrr - churned_mrr, 2) AS net_new_mrr,
        ending_mrr,
        ROUND(ending_mrr * 12.0, 2) AS arr,
        active_accounts,
        ROUND(
            CASE
                WHEN opening_mrr > 0
                THEN (opening_mrr - contraction_mrr - churned_mrr) * 100.0 / opening_mrr
                ELSE 100.0
            END, 2
        ) AS monthly_grr_pct,
        ROUND(
            CASE
                WHEN opening_mrr > 0
                THEN (opening_mrr + expansion_mrr - contraction_mrr - churned_mrr) * 100.0 / opening_mrr
                ELSE 100.0
            END, 2
        ) AS monthly_nrr_pct,
        ROUND(
            CASE
                WHEN recognized_revenue > 0
                THEN gross_profit * 100.0 / recognized_revenue
                ELSE 0.0
            END, 2
        ) AS gross_margin_pct
    FROM monthly_bridge
)
SELECT
    year_month,
    opening_mrr,
    new_mrr,
    expansion_mrr,
    contraction_mrr,
    churned_mrr,
    net_new_mrr,
    ending_mrr,
    arr,
    active_accounts,
    monthly_grr_pct,
    monthly_nrr_pct,
    gross_margin_pct,
    ROUND(
        (ending_mrr - LAG(ending_mrr) OVER (ORDER BY year_month)) * 100.0
        / NULLIF(LAG(ending_mrr) OVER (ORDER BY year_month), 0),
        2
    ) AS mom_mrr_growth_pct,
    ROUND(
        SUM(net_new_mrr) OVER (
            ORDER BY year_month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW
        ),
        2
    ) AS ttm_net_new_mrr
FROM retention_ratios
ORDER BY year_month;
