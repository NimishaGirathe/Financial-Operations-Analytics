-- 04_ar_payment_leakage_dunning.sql
-- Oracle AR Subledger Billing Friction, Dunning Recovery, Processing Fee Drag,
-- and Net Revenue Leakage by Payment Method and Customer Segment.

WITH ar_stats AS (
    SELECT
        t.payment_method,
        c.segment,
        COUNT(*) AS total_invoices,
        SUM(CASE WHEN t.billing_status = 'Settled' THEN 1 ELSE 0 END) AS settled_count,
        SUM(CASE WHEN t.billing_status = 'Recovered' THEN 1 ELSE 0 END) AS recovered_count,
        SUM(CASE WHEN t.billing_status = 'Written-Off' THEN 1 ELSE 0 END) AS writeoff_count,
        ROUND(SUM(t.gross_amount), 2) AS gross_billed,
        ROUND(SUM(t.processing_fee), 2) AS total_processing_fees,
        ROUND(SUM(t.net_collected_amount), 2) AS net_collected,
        ROUND(SUM(CASE WHEN t.billing_status = 'Written-Off' THEN t.gross_amount ELSE 0 END), 2) AS written_off_revenue,
        ROUND(AVG(t.days_past_due), 2) AS avg_dpd
    FROM fact_transactions t
    INNER JOIN dim_customers c
        ON t.customer_id = c.customer_id
    GROUP BY t.payment_method, c.segment
)
SELECT
    payment_method,
    segment,
    total_invoices,
    ROUND((recovered_count + writeoff_count) * 100.0 / NULLIF(total_invoices, 0), 2) AS initial_failure_rate_pct,
    ROUND(recovered_count * 100.0 / NULLIF(recovered_count + writeoff_count, 0), 2) AS dunning_recovery_rate_pct,
    gross_billed,
    total_processing_fees,
    written_off_revenue,
    net_collected,
    ROUND(total_processing_fees * 100.0 / NULLIF(gross_billed, 0), 2) AS fee_drag_pct,
    ROUND(written_off_revenue * 100.0 / NULLIF(gross_billed, 0), 2) AS leakage_rate_pct,
    avg_dpd
FROM ar_stats
ORDER BY written_off_revenue DESC;
