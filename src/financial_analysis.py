"""Core financial operations analytics: cohorts, unit economics, variance, RFM & clustering."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from src.config import DATA_DIR, OUTPUT_DIR


def compute_cohort_matrices(
    mrr_df: pd.DataFrame, dim_customers: pd.DataFrame
) -> Dict[str, pd.DataFrame]:
    """Compute exact calendar-month logo retention, NRR revenue retention, and cumulative GP."""
    merged = mrr_df[mrr_df["is_active"] == 1].merge(
        dim_customers[["customer_id", "cohort_month"]], on="customer_id", how="left"
    )
    tx_ym = pd.to_datetime(merged["year_month"] + "-01")
    co_ym = pd.to_datetime(merged["cohort_month"] + "-01")
    merged["cohort_age"] = (tx_ym.dt.year - co_ym.dt.year) * 12 + (tx_ym.dt.month - co_ym.dt.month)

    cohort_counts = (
        merged.groupby(["cohort_month", "cohort_age"])["customer_id"]
        .nunique()
        .unstack("cohort_age")
    )
    cohort_mrr = (
        merged.groupby(["cohort_month", "cohort_age"])["ending_mrr"]
        .sum()
        .unstack("cohort_age")
    )
    cohort_gp = (
        merged.groupby(["cohort_month", "cohort_age"])["gross_profit"]
        .sum()
        .unstack("cohort_age")
        .fillna(0.0)
    )

    init_logos = cohort_counts[0]
    init_mrr = cohort_mrr[0]

    logo_retention_pct = cohort_counts.divide(init_logos, axis=0) * 100.0
    nrr_retention_pct = cohort_mrr.divide(init_mrr, axis=0) * 100.0
    cum_gp_per_logo = cohort_gp.cumsum(axis=1).divide(init_logos, axis=0)
    # Mask unrealized future triangle periods where logo retention is NaN
    cum_gp_per_logo = cum_gp_per_logo.where(cohort_counts.notna())

    return {
        "logo_retention_pct": logo_retention_pct.round(2),
        "nrr_retention_pct": nrr_retention_pct.round(2),
        "cum_gp_per_logo": cum_gp_per_logo.round(2),
        "cohort_counts": cohort_counts,
        "cohort_mrr": cohort_mrr.round(2),
    }


def compute_unit_economics(
    dim_customers: pd.DataFrame, mrr_df: pd.DataFrame
) -> Dict[str, pd.DataFrame]:
    """Compute Segment, Plan, and Entity/Region unit economics with COGS decomposition."""
    fy24 = mrr_df[mrr_df["year_month"] >= "2024-01"]

    def _agg_table(group_col: str) -> pd.DataFrame:
        cust_grp = dim_customers.groupby(group_col, as_index=False).agg(
            total_accounts=("customer_id", "count"),
            active_accounts=("is_churned", lambda s: int((s == 0).sum())),
            churned_accounts=("is_churned", "sum"),
            current_mrr=("current_mrr", lambda s: round(float(s[dim_customers.loc[s.index, "is_churned"] == 0].sum()), 2)),
            avg_cac=("cac", "mean"),
            total_cac=("cac", "sum"),
            realized_revenue=("realized_revenue", "sum"),
            realized_gross_profit=("realized_gross_profit", "sum"),
            avg_ltv_rev=("realized_revenue", "mean"),
            avg_ltv_gp=("realized_gross_profit", "mean"),
            avg_tenure_m=("tenure_months", "mean"),
        )
        cogs_grp = mrr_df.groupby(group_col if group_col in mrr_df.columns else "segment", as_index=False)
        if group_col in mrr_df.columns:
            cogs_break = cogs_grp.agg(
                cogs_hosting=("cogs_hosting", "sum"),
                cogs_support=("cogs_support", "sum"),
                cogs_payment_fees=("cogs_payment_fees", "sum"),
            )
            cust_grp = cust_grp.merge(cogs_break, on=group_col, how="left")

        if group_col in fy24.columns:
            ret_grp = fy24.groupby(group_col, as_index=False).agg(
                fy24_open_mrr=("opening_mrr", "sum"),
                fy24_exp=("expansion_mrr", "sum"),
                fy24_con=("contraction_mrr", "sum"),
                fy24_churn=("churned_mrr", "sum"),
            )
            cust_grp = cust_grp.merge(ret_grp, on=group_col, how="left")
            cust_grp["fy24_ann_grr_pct"] = (
                (1.0 - (cust_grp["fy24_con"] + cust_grp["fy24_churn"]) / cust_grp["fy24_open_mrr"]) ** 12 * 100.0
            ).round(2)
            cust_grp["fy24_ann_nrr_pct"] = (
                (1.0 + (cust_grp["fy24_exp"] - cust_grp["fy24_con"] - cust_grp["fy24_churn"]) / cust_grp["fy24_open_mrr"])
                ** 12 * 100.0
            ).round(2)

        cust_grp["logo_churn_pct"] = (cust_grp["churned_accounts"] / cust_grp["total_accounts"] * 100.0).round(2)
        cust_grp["current_arr"] = (cust_grp["current_mrr"] * 12.0).round(2)
        cust_grp["active_arpu"] = (cust_grp["current_mrr"] / cust_grp["active_accounts"]).round(2)
        cust_grp["gross_margin_pct"] = (
            cust_grp["realized_gross_profit"] / cust_grp["realized_revenue"] * 100.0
        ).round(2)
        cust_grp["ltv_gp_to_cac"] = (cust_grp["avg_ltv_gp"] / cust_grp["avg_cac"]).round(2)
        cust_grp["gm_cac_payback_months"] = (
            cust_grp["avg_cac"] / (cust_grp["active_arpu"] * (cust_grp["gross_margin_pct"] / 100.0))
        ).round(1)
        return cust_grp.sort_values("current_mrr", ascending=False).reset_index(drop=True)

    return {
        "segment_economics": _agg_table("segment"),
        "plan_economics": _agg_table("current_plan"),
        "region_economics": _agg_table("region"),
    }


def compute_gl_variance(gl_df: pd.DataFrame) -> pd.DataFrame:
    """Compute FY2024 Oracle GL Actual vs Budget variance with Fav/Unfav flags."""
    fy24 = gl_df[gl_df["year"] == "FY24"].copy()
    fy24["account_code"] = fy24["account_code"].astype(str)
    piv = (
        fy24.pivot_table(
            index=["account_code", "account_name"],
            columns="scenario",
            values="amount",
            aggfunc="sum",
            fill_value=0.0,
        )
        .reset_index()
    )
    piv["account_code"] = piv["account_code"].astype(str)
    piv["variance_amt"] = (piv["Actual"] - piv["Budget"]).round(2)
    piv["variance_pct"] = np.where(
        piv["Budget"].abs() > 0,
        (piv["variance_amt"] / piv["Budget"].abs() * 100.0).round(2),
        0.0,
    )

    def _status(row: pd.Series) -> str:
        code = str(row["account_code"])
        if code.startswith("4"):
            return "Favorable" if row["variance_amt"] >= 0 else "Unfavorable"
        return "Favorable" if row["variance_amt"] <= 0 else "Unfavorable"

    piv["variance_status"] = piv.apply(_status, axis=1)

    # Add calculated Gross Profit & Contribution Margin summary rows
    def _acct_val(code: str, col: str) -> float:
        sub = piv.loc[piv["account_code"] == code, col]
        return float(sub.iloc[0]) if len(sub) else 0.0

    net_rev_act = sum(_acct_val(c, "Actual") for c in ("40100", "40200", "40300"))
    net_rev_bud = sum(_acct_val(c, "Budget") for c in ("40100", "40200", "40300"))
    cogs_act = sum(_acct_val(c, "Actual") for c in ("51100", "51200", "51300"))
    cogs_bud = sum(_acct_val(c, "Budget") for c in ("51100", "51200", "51300"))
    gp_act = net_rev_act - cogs_act
    gp_bud = net_rev_bud - cogs_bud
    sm_act = _acct_val("61100", "Actual")
    sm_bud = _acct_val("61100", "Budget")
    cm_act = gp_act - sm_act
    cm_bud = gp_bud - sm_bud

    summary_rows = []
    for code, name, act, bud in [
        ("40000", "Net Recognized Revenue", net_rev_act, net_rev_bud),
        ("51000", "Total Cost of Goods Sold (COGS)", cogs_act, cogs_bud),
        ("49000", "Gross Profit", gp_act, gp_bud),
        ("70000", "Operating Contribution Margin", cm_act, cm_bud),
    ]:
        v_amt = round(act - bud, 2)
        v_pct = round(v_amt / abs(bud) * 100.0, 2) if bud != 0 else 0.0
        is_rev = code in ("40000", "49000", "70000")
        status = ("Favorable" if v_amt >= 0 else "Unfavorable") if is_rev else ("Favorable" if v_amt <= 0 else "Unfavorable")
        summary_rows.append({
            "account_code": code,
            "account_name": name,
            "Actual": round(act, 2),
            "Budget": round(bud, 2),
            "variance_amt": v_amt,
            "variance_pct": v_pct,
            "variance_status": status,
        })

    full = pd.concat([piv, pd.DataFrame(summary_rows)], ignore_index=True)
    order = ["40100", "40200", "40300", "40000", "51100", "51200", "51300", "51000", "49000", "61100", "70000"]
    full["sort_key"] = full["account_code"].map({c: i for i, c in enumerate(order)})
    return full.sort_values("sort_key").drop(columns=["sort_key"]).reset_index(drop=True)


def compute_rfm_and_kmeans(
    active_snapshot: pd.DataFrame, dim_customers: pd.DataFrame
) -> Dict[str, pd.DataFrame]:
    """Compute RFM value tiers and Silhouette-validated K-Means behavioral segments."""
    active_cust = dim_customers[dim_customers["is_churned"] == 0].merge(
        active_snapshot[
            [
                "customer_id",
                "usage_score",
                "usage_trend_3m",
                "tickets_last_3m",
                "failed_payments_6m",
                "expansion_count_hist",
            ]
        ],
        on="customer_id",
        how="inner",
    )

    # RFM using tenure (Recency/loyalty proxy on active SaaS base -> billing recency + seat engagement),
    # transaction/tenure frequency, and realized gross profit monetary value
    rfm = active_cust.copy()
    rfm["recency_metric"] = rfm["usage_score"]  # Engagement recency/health for active SaaS
    rfm["frequency_metric"] = rfm["tenure_months"]
    rfm["monetary_metric"] = rfm["realized_gross_profit"]

    rfm["r_score"] = pd.qcut(rfm["recency_metric"].rank(method="first"), q=5, labels=[1, 2, 3, 4, 5]).astype(int)
    rfm["f_score"] = pd.qcut(rfm["frequency_metric"].rank(method="first"), q=5, labels=[1, 2, 3, 4, 5]).astype(int)
    rfm["m_score"] = pd.qcut(rfm["monetary_metric"].rank(method="first"), q=5, labels=[1, 2, 3, 4, 5]).astype(int)

    def _rfm_label(row: pd.Series) -> str:
        r, f, m = row["r_score"], row["f_score"], row["m_score"]
        if r >= 4 and f >= 4 and m >= 4:
            return "Champions"
        if r >= 3 and f >= 3 and m >= 3:
            return "Loyal High-Value"
        if r >= 4 and f <= 2:
            return "Rising New Accounts"
        if r <= 2 and m >= 4:
            return "At-Risk High-Value"
        if r <= 2 and f >= 3:
            return "Disengaged Tenured"
        if r <= 2 and f <= 2:
            return "Early Disengagement"
        return "Core Steady"

    rfm["rfm_segment"] = rfm.apply(_rfm_label, axis=1)
    rfm_summary = (
        rfm.groupby("rfm_segment", as_index=False)
        .agg(
            accounts=("customer_id", "count"),
            total_arr=("current_mrr", lambda s: round(float(s.sum() * 12.0), 2)),
            avg_mrr=("current_mrr", "mean"),
            avg_gp_ltv=("realized_gross_profit", "mean"),
            avg_usage=("usage_score", "mean"),
            avg_nps=("latest_nps_score", "mean"),
        )
        .sort_values("total_arr", ascending=False)
        .round(2)
        .reset_index(drop=True)
    )

    # K-Means clustering with Silhouette sweep across k=3..7
    cluster_cols = [
        "current_mrr",
        "tenure_months",
        "usage_score",
        "usage_trend_3m",
        "latest_nps_score",
        "tickets_last_3m",
    ]
    X_cl = StandardScaler().fit_transform(rfm[cluster_cols].fillna(0.0))
    sil_records = []
    for k in range(3, 8):
        km_tmp = KMeans(n_clusters=k, random_state=42, n_init=15)
        lbl_tmp = km_tmp.fit_predict(X_cl)
        sil_records.append({
            "k": k,
            "inertia": round(float(km_tmp.inertia_), 2),
            "silhouette": round(float(silhouette_score(X_cl, lbl_tmp)), 4),
        })
    sil_df = pd.DataFrame(sil_records)

    # Fit 4 or 5 clusters (pick best silhouette in 4..6 for actionable business granularity)
    best_k = int(sil_df[sil_df["k"].between(4, 6)].sort_values("silhouette", ascending=False).iloc[0]["k"])
    km_final = KMeans(n_clusters=best_k, random_state=42, n_init=20)
    rfm["cluster_id"] = km_final.fit_predict(X_cl)

    cl_summary = (
        rfm.groupby("cluster_id", as_index=False)
        .agg(
            accounts=("customer_id", "count"),
            avg_mrr=("current_mrr", "mean"),
            total_arr=("current_mrr", lambda s: round(float(s.sum() * 12.0), 2)),
            avg_tenure=("tenure_months", "mean"),
            avg_usage=("usage_score", "mean"),
            avg_usage_trend=("usage_trend_3m", "mean"),
            avg_nps=("latest_nps_score", "mean"),
            avg_tickets_3m=("tickets_last_3m", "mean"),
        )
        .round(2)
    )

    # Assign descriptive business cluster names deterministically from centroids
    mean_mrr = cl_summary["avg_mrr"].mean()
    mean_usage = cl_summary["avg_usage"].mean()
    used_names: set[str] = set()
    names = []
    for _, row in cl_summary.iterrows():
        if row["avg_mrr"] >= mean_mrr * 1.65:
            base = "Enterprise Core Champions" if row["avg_usage"] >= mean_usage else "High-ARR At-Risk"
        elif row["avg_usage_trend"] <= -4.0 or row["avg_tickets_3m"] >= 2.2:
            base = "Friction & Support-Heavy"
        elif row["avg_tenure"] >= cl_summary["avg_tenure"].mean() * 1.15 and row["avg_usage"] >= mean_usage:
            base = "Mature Loyal Base"
        elif row["avg_tenure"] < cl_summary["avg_tenure"].mean() * 0.85:
            base = "Growth-Stage Cohort"
        else:
            base = "Steady Mid-Tier"
        name = base
        idx = 2
        while name in used_names:
            name = f"{base} ({idx})"
            idx += 1
        used_names.add(name)
        names.append(name)
    cl_summary["cluster_name"] = names
    cluster_name_map = dict(zip(cl_summary["cluster_id"], cl_summary["cluster_name"]))
    rfm["cluster_name"] = rfm["cluster_id"].map(cluster_name_map)

    return {
        "rfm_customer_table": rfm[
            [
                "customer_id", "segment", "current_plan", "current_mrr", "tenure_months",
                "realized_gross_profit", "usage_score", "r_score", "f_score", "m_score",
                "rfm_segment", "cluster_id", "cluster_name",
            ]
        ],
        "rfm_summary": rfm_summary,
        "cluster_summary": cl_summary.sort_values("total_arr", ascending=False).reset_index(drop=True),
        "silhouette_sweep": sil_df,
    }


def run_financial_analysis(save_outputs: bool = True) -> Dict[str, pd.DataFrame]:
    """Run all core financial operations analytics and persist output tables."""
    dim_customers = pd.read_csv(DATA_DIR / "dim_customers.csv")
    mrr_df = pd.read_csv(DATA_DIR / "fact_mrr_movements.csv")
    gl_df = pd.read_csv(DATA_DIR / "fact_gl_actuals_vs_budget.csv")
    active_snap = pd.read_csv(DATA_DIR / "churn_active_snapshot.csv")
    txn_df = pd.read_csv(DATA_DIR / "fact_transactions.csv")

    cohorts = compute_cohort_matrices(mrr_df, dim_customers)
    econ = compute_unit_economics(dim_customers, mrr_df)
    gl_var = compute_gl_variance(gl_df)
    seg_rfm = compute_rfm_and_kmeans(active_snap, dim_customers)

    ar_summary = (
        txn_df.merge(dim_customers[["customer_id", "segment"]], on="customer_id", how="left")
        .groupby("payment_method", as_index=False)
        .agg(
            total_invoices=("transaction_id", "count"),
            settled=("billing_status", lambda s: int((s == "Settled").sum())),
            recovered=("billing_status", lambda s: int((s == "Recovered").sum())),
            written_off=("billing_status", lambda s: int((s == "Written-Off").sum())),
            gross_billed=("gross_amount", "sum"),
            processing_fees=("processing_fee", "sum"),
            net_collected=("net_collected_amount", "sum"),
        )
    )
    wo_rev = (
        txn_df[txn_df["billing_status"] == "Written-Off"]
        .groupby("payment_method", as_index=False)["gross_amount"]
        .sum()
        .rename(columns={"gross_amount": "written_off_revenue"})
    )
    ar_summary = ar_summary.merge(wo_rev, on="payment_method", how="left")
    ar_summary["written_off_revenue"] = ar_summary["written_off_revenue"].fillna(0.0).round(2)
    ar_summary["failure_rate_pct"] = (
        (ar_summary["recovered"] + ar_summary["written_off"]) / ar_summary["total_invoices"] * 100.0
    ).round(2)
    ar_summary["recovery_rate_pct"] = (
        ar_summary["recovered"] / (ar_summary["recovered"] + ar_summary["written_off"]) * 100.0
    ).round(2)
    ar_summary["fee_drag_pct"] = (ar_summary["processing_fees"] / ar_summary["gross_billed"] * 100.0).round(2)
    ar_summary = ar_summary.sort_values("gross_billed", ascending=False).reset_index(drop=True)

    results = {
        **cohorts,
        **econ,
        "gl_variance_fy24": gl_var,
        "ar_payment_summary": ar_summary,
        **seg_rfm,
    }

    if save_outputs:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        for name in [
            "segment_economics",
            "plan_economics",
            "region_economics",
            "gl_variance_fy24",
            "ar_payment_summary",
            "rfm_customer_table",
            "rfm_summary",
            "cluster_summary",
            "silhouette_sweep",
        ]:
            results[name].to_csv(OUTPUT_DIR / f"{name}.csv", index=False)
        results["logo_retention_pct"].to_csv(OUTPUT_DIR / "cohort_logo_retention_pct.csv")
        results["nrr_retention_pct"].to_csv(OUTPUT_DIR / "cohort_nrr_retention_pct.csv")

    return results


if __name__ == "__main__":
    res = run_financial_analysis()
    print("=== SEGMENT UNIT ECONOMICS ===")
    print(res["segment_economics"].to_string(index=False))
    print("\n=== FY24 GL ACTUAL VS BUDGET ===")
    print(res["gl_variance_fy24"].to_string(index=False))
    print("\n=== AR PAYMENT LEAKAGE ===")
    print(res["ar_payment_summary"].to_string(index=False))
    print("\n=== K-MEANS CLUSTERS ===")
    print(res["cluster_summary"].to_string(index=False))
