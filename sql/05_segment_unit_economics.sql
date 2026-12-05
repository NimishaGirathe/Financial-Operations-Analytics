-- 05_segment_unit_economics.sql
-- Segment Unit Economics: Realized LTV, Gross-Profit LTV, Segmented CAC,
-- LTV:CAC Ratio, Gross-Margin-Adjusted CAC Payback Months, and FY24 NRR/GRR.

WITH segment_customers AS (
    SELECT
        segment,
        COUNT(*) AS total_accounts,
        SUM(CASE WHEN is_churned = 0 THEN 1 ELSE 0 END) AS active_accounts,
        SUM(CASE WHEN is_churned = 1 THEN 1 ELSE 0 END) AS churned_accounts,
        ROUND(AVG(cac), 2) AS avg_cac,
        ROUND(SUM(cac), 2) AS total_cac_spend,
        ROUND(SUM(CASE WHEN is_churned = 0 THEN current_mrr ELSE 0 END), 2) AS current_mrr,
        ROUND(SUM(realized_revenue), 2) AS total_realized_revenue,
        ROUND(SUM(realized_gross_profit), 2) AS total_gross_profit,
        ROUND(AVG(realized_revenue), 2) AS avg_realized_ltv_rev,
        ROUND(AVG(realized_gross_profit), 2) AS avg_realized_ltv_gp,
        ROUND(AVG(tenure_months), 1) AS avg_tenure_months
    FROM dim_customers
    GROUP BY segment
),
fy24_retention AS (
    SELECT
        segment,
        ROUND(SUM(opening_mrr), 2) AS fy24_open_mrr_sum,
        ROUND(SUM(expansion_mrr), 2) AS fy24_expansion_mrr,
        ROUND(SUM(contraction_mrr), 2) AS fy24_contraction_mrr,
        ROUND(SUM(churned_mrr), 2) AS fy24_churned_mrr
    FROM fact_mrr_movements
    WHERE year_month >= '2024-01'
    GROUP BY segment
)
SELECT
    sc.segment,
    sc.total_accounts,
    sc.active_accounts,
    ROUND(sc.churned_accounts * 100.0 / NULLIF(sc.total_accounts, 0), 2) AS cumulative_logo_churn_pct,
    sc.current_mrr,
    ROUND(sc.current_mrr * 12.0, 2) AS current_arr,
    ROUND(sc.current_mrr / NULLIF(sc.active_accounts, 0), 2) AS active_arpu,
    sc.total_realized_revenue,
    sc.total_gross_profit,
    ROUND(sc.total_gross_profit * 100.0 / NULLIF(sc.total_realized_revenue, 0), 2) AS gross_margin_pct,
    sc.avg_cac,
    sc.avg_realized_ltv_gp,
    ROUND(sc.avg_realized_ltv_gp / NULLIF(sc.avg_cac, 0), 2) AS ltv_gp_to_cac_ratio,
    ROUND(
        sc.avg_cac / NULLIF(
            (sc.current_mrr / NULLIF(sc.active_accounts, 0))
            * (sc.total_gross_profit / NULLIF(sc.total_realized_revenue, 0)),
            0
        ),
        1
    ) AS gm_cac_payback_months,
    ROUND(
        (1.0 - (fr.fy24_contraction_mrr + fr.fy24_churned_mrr) / NULLIF(fr.fy24_open_mrr_sum, 0)) * 100.0,
        2
    ) AS avg_monthly_grr_pct,
    ROUND(
        (1.0 + (fr.fy24_expansion_mrr - fr.fy24_contraction_mrr - fr.fy24_churned_mrr) / NULLIF(fr.fy24_open_mrr_sum, 0)) * 100.0,
        2
    ) AS avg_monthly_nrr_pct
FROM segment_customers sc
INNER JOIN fy24_retention fr
    ON sc.segment = fr.segment
ORDER BY sc.current_mrr DESC;
