"""Publication-grade financial operations visualizations (300 DPI PNG suite)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import seaborn as sns

from src.config import DATA_DIR, OUTPUT_DIR, VIZ_DIR

# Clean corporate CFO / FP&A visual style
PALETTE = {
    "navy": "#1B365D",
    "blue": "#2B6CB0",
    "teal": "#0D9488",
    "green": "#15803D",
    "amber": "#D97706",
    "red": "#DC2626",
    "slate": "#475569",
    "light_bg": "#F8FAFC",
    "grid": "#E2E8F0",
}


def _apply_style() -> None:
    plt.rcParams.update({
        "figure.facecolor": "white",
        "axes.facecolor": "#F8FAFC",
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.9,
        "axes.grid": True,
        "grid.color": "#E2E8F0",
        "grid.linestyle": "--",
        "grid.linewidth": 0.6,
        "font.family": "sans-serif",
        "font.size": 10,
        "axes.titlesize": 12,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "axes.labelweight": "bold",
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.frameon": True,
        "legend.facecolor": "white",
        "legend.edgecolor": "#CBD5E1",
    })


def _fmt_millions(x, _pos=None):
    if abs(x) >= 1e6:
        return f"${x / 1e6:.1f}M"
    if abs(x) >= 1e3:
        return f"${x / 1e3:.0f}K"
    return f"${x:,.0f}"


def generate_all_visuals(
    fin_results: Dict[str, object],
    fc_results: Dict[str, object],
    churn_results: Dict[str, object],
    viz_dir: Path = VIZ_DIR,
) -> list[Path]:
    """Generate the complete 7-chart executive visualization suite."""
    _apply_style()
    viz_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []

    kpis = pd.read_csv(DATA_DIR / "fact_monthly_kpis.csv").sort_values("year_month").reset_index(drop=True)
    kpis["date"] = pd.to_datetime(kpis["year_month"] + "-01")
    seg_econ = fin_results["segment_economics"]
    gl_var = fin_results["gl_variance_fy24"]
    ar_sum = fin_results["ar_payment_summary"]
    rfm_sum = fin_results["rfm_summary"]
    cl_sum = fin_results["cluster_summary"]
    logo_ret = fin_results["logo_retention_pct"]
    nrr_ret = fin_results["nrr_retention_pct"]

    fy25_models = fc_results["fy25_models"].copy()
    fy25_models["date"] = pd.to_datetime(fy25_models["year_month"] + "-01")
    fy25_scen = fc_results["fy25_scenarios"].copy()
    fy25_scen["date"] = pd.to_datetime(fy25_scen["year_month"] + "-01")
    holdout = fc_results["holdout"].copy()
    holdout["date"] = pd.to_datetime(holdout["year_month"] + "-01")
    bench = fc_results["benchmark"]

    churn_comp = churn_results["comparison"]
    feat_imp = churn_results["feature_importance"]
    risk_sum = churn_results["risk_summary"]
    roi_sum = churn_results["roi_summary"]
    all_scored = churn_results["all_scored"]

    # ------------------------------------------------------------------
    # 1. EXECUTIVE OVERVIEW DASHBOARD
    # ------------------------------------------------------------------
    fig = plt.figure(figsize=(21, 13))
    gs = fig.add_gridspec(3, 3, height_ratios=[0.55, 1.35, 1.25], hspace=0.42, wspace=0.46)

    # Top KPI Ribbon spanning all 3 columns
    ax_kpi = fig.add_subplot(gs[0, :])
    ax_kpi.axis("off")
    latest = kpis.iloc[-1]
    fy24_rev = kpis[kpis["year_month"] >= "2024-01"]["recognized_revenue"].sum()
    fy25_base_rev = fy25_scen[fy25_scen["scenario"] == "Forecast_Base"]["recognized_revenue"].sum()
    ent_nrr = float(seg_econ.loc[seg_econ["segment"] == "Enterprise", "fy24_ann_nrr_pct"].iloc[0])
    top_auc = float(churn_comp.iloc[0]["Holdout_ROC_AUC"])

    cards = [
        ("Ending ARR (Dec '24)", f"${latest['arr'] / 1e6:.2f}M", f"MRR ${latest['ending_mrr'] / 1e6:.2f}M | {int(latest['active_customers']):,} logos", PALETTE["navy"]),
        ("FY24 Recognized Rev", f"${fy24_rev / 1e6:.2f}M", f"Gross Margin {latest['gross_margin_pct']:.1f}%", PALETTE["blue"]),
        ("Enterprise Ann. NRR", f"{ent_nrr:.1f}%", f"Mid-Mkt GM {seg_econ.loc[seg_econ['segment']=='Mid-Market','gross_margin_pct'].iloc[0]:.1f}%", PALETTE["teal"]),
        ("FY25 Base Forecast", f"${fy25_base_rev / 1e6:.2f}M", f"SARIMAX MAPE {bench.iloc[0]['MAPE_pct']:.2f}%", PALETTE["green"]),
        ("Top-250 Churn ROI", f"{roi_sum['top250_roi_pct']:,.0f}%", f"Save ${roi_sum['top250_expected_saved_arr'] / 1e3:.0f}K | AUC {top_auc:.3f}", PALETTE["amber"]),
    ]
    n_cards = len(cards)
    card_w = 0.184
    gap = (1.0 - n_cards * card_w) / (n_cards - 1)
    for idx, (title, val, sub, clr) in enumerate(cards):
        x0 = idx * (card_w + gap)
        rect = plt.Rectangle((x0, 0.08), card_w, 0.84, facecolor="#F8FAFC", edgecolor=clr, linewidth=2.0, transform=ax_kpi.transAxes, clip_on=False)
        ax_kpi.add_patch(rect)
        top_bar = plt.Rectangle((x0, 0.78), card_w, 0.14, facecolor=clr, edgecolor=clr, transform=ax_kpi.transAxes, clip_on=False)
        ax_kpi.add_patch(top_bar)
        ax_kpi.text(x0 + card_w / 2, 0.85, title, ha="center", va="center", color="white", fontsize=9.5, fontweight="bold", transform=ax_kpi.transAxes)
        ax_kpi.text(x0 + card_w / 2, 0.50, val, ha="center", va="center", color=clr, fontsize=17, fontweight="bold", transform=ax_kpi.transAxes)
        ax_kpi.text(x0 + card_w / 2, 0.22, sub, ha="center", va="center", color="#475569", fontsize=8.5, transform=ax_kpi.transAxes)

    # Panel 1: Revenue Trajectory & FY25 Base/Upside/Downside Forecast
    ax1 = fig.add_subplot(gs[1, :2])
    ax1.plot(kpis["date"], kpis["recognized_revenue"], color=PALETTE["navy"], lw=2.3, label="Historical Recognized Revenue (FY20–FY24)")
    for scen, clr, ls in [
        ("Forecast_Upside", PALETTE["green"], "--"),
        ("Forecast_Base", PALETTE["blue"], "-"),
        ("Forecast_Downside", PALETTE["red"], "--"),
    ]:
        s_df = fy25_scen[fy25_scen["scenario"] == scen]
        ax1.plot(s_df["date"], s_df["recognized_revenue"], color=clr, lw=2.2, linestyle=ls, label=scen.replace("_", " "))
    up_s = fy25_scen[fy25_scen["scenario"] == "Forecast_Upside"]["recognized_revenue"].to_numpy()
    dn_s = fy25_scen[fy25_scen["scenario"] == "Forecast_Downside"]["recognized_revenue"].to_numpy()
    ax1.fill_between(fy25_models["date"], dn_s, up_s, color=PALETTE["blue"], alpha=0.12, label="FY25 Scenario Band")
    ax1.axvline(pd.to_datetime("2024-12-15"), color="#64748B", ls=":", lw=1.2)
    ax1.set_title("Monthly Recognized Revenue & FY25 FP&A Scenario Range", pad=8)
    ax1.set_ylabel("Monthly Revenue ($)")
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    ax1.xaxis.set_major_locator(mdates.MonthLocator(interval=6))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax1.tick_params(axis="x", rotation=30)
    ax1.legend(loc="upper left", fontsize=8.5, ncol=2)

    # Panel 2: FY24 MRR Waterfall Bridge
    ax2 = fig.add_subplot(gs[1, 2])
    fy24_mrr = kpis[kpis["year_month"] >= "2024-01"]
    open_24 = float(fy24_mrr.iloc[0]["opening_mrr"])
    new_24 = float(fy24_mrr["new_mrr"].sum())
    exp_24 = float(fy24_mrr["expansion_mrr"].sum())
    con_24 = -float(fy24_mrr["contraction_mrr"].sum())
    ch_24 = -float(fy24_mrr["churned_mrr"].sum())
    end_24 = float(fy24_mrr.iloc[-1]["ending_mrr"])

    wf_labels = ["Open\nFY24", "+ New\nMRR", "+ Expan-\nsion", "- Con-\ntraction", "- Churn", "Close\nFY24"]
    wf_vals = [open_24, new_24, exp_24, con_24, ch_24, end_24]
    bottoms = [0, open_24, open_24 + new_24, open_24 + new_24 + exp_24 + con_24, open_24 + new_24 + exp_24 + con_24 + ch_24, 0]
    heights = [open_24, new_24, exp_24, abs(con_24), abs(ch_24), end_24]
    wf_colors = [PALETTE["slate"], PALETTE["blue"], PALETTE["teal"], PALETTE["amber"], PALETTE["red"], PALETTE["navy"]]
    bars = ax2.bar(wf_labels, heights, bottom=bottoms, color=wf_colors, edgecolor="white", width=0.62)
    for bar, btm, h, val in zip(bars, bottoms, heights, wf_vals):
        y_pos = btm + h + 25000
        ax2.text(bar.get_x() + bar.get_width() / 2, y_pos, f"${val / 1e3:+.0f}K" if val != open_24 and val != end_24 else f"${val / 1e6:.2f}M", ha="center", va="bottom", fontsize=8, fontweight="bold")
    ax2.set_ylim(0, end_24 * 1.16)
    ax2.set_title("FY2024 MRR Waterfall Bridge", pad=8)
    ax2.yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))

    # Panel 3: Segment ARR & Gross Margin %
    ax3 = fig.add_subplot(gs[2, 0])
    seg_ord = seg_econ.sort_values("current_arr", ascending=True)
    y_pos = np.arange(len(seg_ord))
    ax3.barh(y_pos, seg_ord["current_arr"], color=PALETTE["blue"], alpha=0.88, height=0.58)
    ax3.set_yticks(y_pos)
    ax3.set_yticklabels(seg_ord["segment"], fontweight="bold")
    ax3.xaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    ax3.set_xlim(0, seg_ord["current_arr"].max() * 1.52)
    for i, (_, r) in enumerate(seg_ord.iterrows()):
        ax3.text(r["current_arr"] + 140000, i, f"${r['current_arr']/1e6:.2f}M ({r['gross_margin_pct']:.1f}% GM)", va="center", fontsize=8.5, fontweight="bold")
    ax3.set_title("Active ARR & Gross Margin by Segment", pad=8)

    # Panel 4: FY24 GL Actual vs Budget Variance
    ax4 = fig.add_subplot(gs[2, 1])
    gl_plot = gl_var[gl_var["account_code"].isin(["40100", "40200", "40300", "51100", "51200", "51300", "61100"])].copy()
    short_names = {
        "40100": "40100 Base Rev",
        "40200": "40200 Expansion",
        "40300": "40300 Write-Offs",
        "51100": "51100 Hosting",
        "51200": "51200 Support",
        "51300": "51300 Pay Fees",
        "61100": "61100 S&M CAC",
    }
    gl_plot["short"] = gl_plot["account_code"].map(short_names)
    # Show Profit Impact (+ favorable, - unfavorable)
    gl_plot["profit_impact"] = np.where(
        gl_plot["account_code"].str.startswith("4"), gl_plot["variance_amt"], -gl_plot["variance_amt"]
    )
    gl_plot = gl_plot.sort_values("profit_impact")
    c_var = [PALETTE["green"] if v >= 0 else PALETTE["red"] for v in gl_plot["profit_impact"]]
    ax4.barh(gl_plot["short"], gl_plot["profit_impact"], color=c_var, height=0.6)
    ax4.axvline(0, color="#1E293B", lw=1)
    ax4.xaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    ax4.set_xlim(gl_plot["profit_impact"].min() * 1.45, max(gl_plot["profit_impact"].max(), 50000) * 1.55)
    for i, (_, r) in enumerate(gl_plot.iterrows()):
        v = r["profit_impact"]
        ha = "right" if v < 0 else "left"
        off = -8000 if v < 0 else 8000
        ax4.text(v + off, i, f"${v/1e3:+.1f}K", va="center", ha=ha, fontsize=8, fontweight="bold")
    ax4.set_title("FY24 GL Variance Profit Impact (Act vs Bud)", pad=8)

    # Panel 5: Active Churn Exposure by Risk Tier
    ax5 = fig.add_subplot(gs[2, 2])
    tier_colors = [PALETTE["green"], PALETTE["blue"], PALETTE["amber"], PALETTE["red"]]
    x_t = np.arange(len(risk_sum))
    bars_r = ax5.bar(x_t, risk_sum["expected_arr_at_risk"], color=tier_colors, width=0.58)
    ax5.set_xticks(x_t)
    ax5.set_xticklabels([f"{t}\n({int(n):,})" for t, n in zip(risk_sum["risk_tier"], risk_sum["active_accounts"])], fontsize=8.5)
    ax5.yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    ax5.set_ylim(0, risk_sum["expected_arr_at_risk"].max() * 1.25)
    for b, (_, r) in zip(bars_r, risk_sum.iterrows()):
        ax5.text(b.get_x() + b.get_width() / 2, r["expected_arr_at_risk"] + 12000, f"${r['expected_arr_at_risk']/1e3:.0f}K\n({r['avg_churn_prob']*100:.1f}%)", ha="center", va="bottom", fontsize=8, fontweight="bold")
    ax5.set_title("Calibrated Expected ARR at Risk (Active Base)", pad=8)

    fig.suptitle("SaaS Financial Operations & FP&A Analytics — Executive Dashboard", fontsize=16, fontweight="bold", color=PALETTE["navy"], y=0.97)
    p1 = viz_dir / "01_executive_overview_dashboard.png"
    fig.savefig(p1, dpi=300, bbox_inches="tight")
    plt.close(fig)
    saved.append(p1)

    # ------------------------------------------------------------------
    # 2. MRR WATERFALL & NRR / GRR BRIDGE
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(17, 6.5))
    sub24 = kpis[kpis["year_month"] >= "2023-01"].copy()
    x_m = np.arange(len(sub24))
    axes[0].bar(x_m, sub24["new_mrr"], label="New MRR", color=PALETTE["blue"], width=0.65)
    axes[0].bar(x_m, sub24["expansion_mrr"], bottom=sub24["new_mrr"], label="Expansion MRR", color=PALETTE["teal"], width=0.65)
    axes[0].bar(x_m, -sub24["churned_mrr"], label="Churned MRR", color=PALETTE["red"], width=0.65)
    axes[0].bar(x_m, -sub24["contraction_mrr"], bottom=-sub24["churned_mrr"], label="Contraction MRR", color=PALETTE["amber"], width=0.65)
    axes[0].plot(x_m, sub24["net_new_mrr"], color=PALETTE["navy"], marker="o", ms=4, lw=2, label="Net New MRR")
    axes[0].axhline(0, color="#1E293B", lw=0.9)
    axes[0].set_xticks(x_m[::3])
    axes[0].set_xticklabels(sub24["year_month"].iloc[::3], rotation=35, ha="right")
    axes[0].yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    axes[0].set_title("Monthly MRR Movements & Net New MRR (2023–2024)")
    axes[0].legend(loc="upper left", fontsize=8.5, ncol=2)

    seg_ret = seg_econ.sort_values("fy24_ann_nrr_pct", ascending=True)
    y_s = np.arange(len(seg_ret))
    h_b = 0.34
    axes[1].barh(y_s - h_b / 2, seg_ret["fy24_ann_grr_pct"], height=h_b, label="Annualized GRR %", color=PALETTE["slate"])
    axes[1].barh(y_s + h_b / 2, seg_ret["fy24_ann_nrr_pct"], height=h_b, label="Annualized NRR %", color=PALETTE["teal"])
    axes[1].axvline(100.0, color=PALETTE["navy"], ls="--", lw=1.4, label="100% Net Expansion Benchmark")
    axes[1].set_yticks(y_s)
    axes[1].set_yticklabels(seg_ret["segment"], fontweight="bold")
    axes[1].set_xlim(75, 114)
    for i, (_, r) in enumerate(seg_ret.iterrows()):
        axes[1].text(r["fy24_ann_grr_pct"] + 0.4, i - h_b / 2, f"{r['fy24_ann_grr_pct']:.1f}%", va="center", fontsize=8.5, fontweight="bold")
        nrr_v = r["fy24_ann_nrr_pct"]
        if 96.0 <= nrr_v <= 100.5:
            axes[1].text(nrr_v - 0.6, i + h_b / 2, f"{nrr_v:.1f}%", va="center", ha="right", fontsize=8.5, fontweight="bold", color="white")
        else:
            axes[1].text(nrr_v + 0.4, i + h_b / 2, f"{nrr_v:.1f}%", va="center", fontsize=8.5, fontweight="bold", color=PALETTE["teal"])
    axes[1].set_title("FY2024 Annualized GRR vs NRR by Segment")
    axes[1].legend(loc="lower right", fontsize=8.5)

    fig.suptitle("Revenue Retention & MRR Growth Mechanics", fontsize=14, fontweight="bold", color=PALETTE["navy"], y=1.02)
    plt.tight_layout()
    p2 = viz_dir / "02_mrr_waterfall_and_nrr_bridge.png"
    fig.savefig(p2, dpi=300, bbox_inches="tight")
    plt.close(fig)
    saved.append(p2)

    # ------------------------------------------------------------------
    # 3. TIME SERIES DIAGNOSTICS, BENCHMARK & SCENARIOS
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(2, 2, figsize=(17, 10.5))
    decomp = fc_results["decomposition"]
    axes[0, 0].plot(decomp.trend.index, decomp.trend, color=PALETTE["navy"], lw=2.2, label="Trend")
    axes[0, 0].plot(decomp.observed.index, decomp.observed, color=PALETTE["blue"], alpha=0.45, lw=1.5, label="Observed Revenue")
    axes[0, 0].yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    axes[0, 0].set_title(f"Revenue Trend vs Observed (Seasonal Strength = {fc_results['diagnostics']['seasonal_strength']:.3f})")
    axes[0, 0].legend(fontsize=8.5)

    axes[0, 1].plot(decomp.seasonal.index, decomp.seasonal, color=PALETTE["teal"], lw=2)
    axes[0, 1].axhline(0, color="#64748B", ls="--", lw=1)
    axes[0, 1].yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    axes[0, 1].set_title("Extracted Seasonal Component (Q1/Q4 Surge & Summer Dip)")

    # Holdout 2024 comparison
    axes[1, 0].plot(holdout["date"], holdout["Actual"], color=PALETTE["navy"], marker="o", lw=2.4, label="Actual FY24")
    axes[1, 0].plot(holdout["date"], holdout["SARIMAX"], color=PALETTE["green"], marker="s", ls="--", lw=2, label="SARIMAX")
    axes[1, 0].plot(holdout["date"], holdout["Prophet"], color=PALETTE["amber"], ls="-.", lw=1.8, label="Prophet")
    axes[1, 0].plot(holdout["date"], holdout["Driver_Based_SaaS"], color=PALETTE["red"], ls=":", lw=1.8, label="Driver-Based")
    axes[1, 0].yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    axes[1, 0].xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    axes[1, 0].tick_params(axis="x", rotation=30)
    axes[1, 0].set_title("2024 Out-of-Sample Holdout Validation")
    axes[1, 0].legend(fontsize=8.5)

    # Benchmark MAPE bar chart
    b_ord = bench.sort_values("MAPE_pct")
    y_b = np.arange(len(b_ord))
    axes[1, 1].barh(y_b - 0.17, b_ord["MAPE_pct"], height=0.32, color=PALETTE["blue"], label="2024 Holdout MAPE %")
    axes[1, 1].barh(y_b + 0.17, b_ord["Rolling_CV_6m_MAPE_pct"], height=0.32, color=PALETTE["teal"], label="3-Fold Rolling CV MAPE %")
    axes[1, 1].set_yticks(y_b)
    axes[1, 1].set_yticklabels(b_ord["Model"], fontweight="bold")
    axes[1, 1].set_xlim(0, max(b_ord["MAPE_pct"].max(), b_ord["Rolling_CV_6m_MAPE_pct"].max()) * 1.28)
    for i, (_, r) in enumerate(b_ord.iterrows()):
        axes[1, 1].text(r["MAPE_pct"] + 0.08, i - 0.17, f"{r['MAPE_pct']:.2f}%", va="center", fontsize=8.5, fontweight="bold")
        axes[1, 1].text(r["Rolling_CV_6m_MAPE_pct"] + 0.08, i + 0.17, f"{r['Rolling_CV_6m_MAPE_pct']:.2f}%", va="center", fontsize=8.5, fontweight="bold", color=PALETTE["teal"])
    axes[1, 1].set_title("Forecast Accuracy Benchmark (Holdout & Rolling-Origin CV)")
    axes[1, 1].set_xlabel("Mean Absolute Percentage Error (%) — Lower is Better")
    axes[1, 1].legend(loc="lower right", fontsize=8.5)

    fig.suptitle("Time-Series Forecasting Diagnostics & Model Selection", fontsize=14, fontweight="bold", color=PALETTE["navy"], y=1.01)
    plt.tight_layout()
    p3 = viz_dir / "03_time_series_forecasting_and_scenarios.png"
    fig.savefig(p3, dpi=300, bbox_inches="tight")
    plt.close(fig)
    saved.append(p3)

    # ------------------------------------------------------------------
    # 4. LEAKAGE-FREE CHURN MODELING & INTERVENTION ROI
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(2, 2, figsize=(17, 10.5))
    # ROC Curves
    roc_colors = [PALETTE["navy"], PALETTE["blue"], PALETTE["teal"], PALETTE["amber"], PALETTE["red"]]
    for idx, (_, row) in enumerate(churn_comp.iterrows()):
        mname = row["Model"]
        fpr, tpr = churn_results["roc_curves"][mname]
        axes[0, 0].plot(fpr, tpr, lw=2.1, color=roc_colors[idx % len(roc_colors)], label=f"{mname} (AUC={row['Holdout_ROC_AUC']:.3f} | PR={row['Holdout_PR_AUC']:.3f})")
    axes[0, 0].plot([0, 1], [0, 1], "k--", lw=1, alpha=0.6)
    axes[0, 0].set_title("Leakage-Free Churn ROC Curves (2024-06 Cutoff -> 6m Churn)")
    axes[0, 0].set_xlabel("False Positive Rate")
    axes[0, 0].set_ylabel("True Positive Rate")
    axes[0, 0].legend(loc="lower right", fontsize=8)

    # Top 10 Permutation Importances
    top_fi = feat_imp.head(10).sort_values("perm_importance_auc")
    axes[0, 1].barh(top_fi["feature"], top_fi["perm_importance_auc"], color=PALETTE["blue"], alpha=0.9)
    axes[0, 1].set_xlim(0, top_fi["perm_importance_auc"].max() * 1.25)
    for i, (_, r) in enumerate(top_fi.iterrows()):
        axes[0, 1].text(r["perm_importance_auc"] + 0.001, i, f"{r['perm_importance_auc']:.4f}", va="center", fontsize=8.5, fontweight="bold")
    axes[0, 1].set_title("Top 10 Churn Drivers (Holdout Permutation ROC-AUC Impact)")
    axes[0, 1].set_xlabel("Mean ROC-AUC Drop When Permuted")

    # Active Base Total ARR vs Expected ARR at Risk
    x_r = np.arange(len(risk_sum))
    ax_r2 = axes[1, 0].twinx()
    b1 = axes[1, 0].bar(x_r - 0.18, risk_sum["total_arr"], width=0.35, color=PALETTE["slate"], alpha=0.75, label="Total Active ARR ($)")
    b2 = ax_r2.bar(x_r + 0.18, risk_sum["expected_arr_at_risk"], width=0.35, color=PALETTE["red"], alpha=0.85, label="Expected ARR at Risk ($)")
    axes[1, 0].set_xticks(x_r)
    axes[1, 0].set_xticklabels(risk_sum["risk_tier"], fontweight="bold")
    axes[1, 0].yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    ax_r2.yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    axes[1, 0].set_title("Active Base ARR vs Calibrated Expected Loss by Risk Tier")
    h1, l1 = axes[1, 0].get_legend_handles_labels()
    h2, l2 = ax_r2.get_legend_handles_labels()
    axes[1, 0].legend(h1 + h2, l1 + l2, loc="upper right", fontsize=8.5)

    # Cumulative Expected ARR Saved Curve (Ranked by Expected ARR at Risk)
    ranked = all_scored.sort_values("expected_arr_at_risk", ascending=False).reset_index(drop=True)
    cum_saved = ranked["expected_arr_at_risk"].cumsum() * 0.35
    x_acct = np.arange(1, len(ranked) + 1)
    axes[1, 1].plot(x_acct, cum_saved, color=PALETTE["green"], lw=2.5, label="Expected Saved ARR (35% CS Save Rate)")
    axes[1, 1].plot(x_acct, x_acct * 150.0, color=PALETTE["amber"], ls="--", lw=1.8, label="Cumulative CS Intervention Cost ($150/acct)")
    axes[1, 1].axvline(250, color=PALETTE["navy"], ls=":", lw=1.5)
    axes[1, 1].scatter([250], [cum_saved.iloc[249]], color=PALETTE["navy"], zorder=5, s=60)
    axes[1, 1].annotate(
        f"Top 250 Accounts:\nSave ${cum_saved.iloc[249]/1e3:.1f}K vs $37.5K Cost\n({roi_sum['top250_roi_pct']:,.0f}% ROI)",
        xy=(250, cum_saved.iloc[249]),
        xytext=(850, cum_saved.iloc[249] * 0.65),
        arrowprops=dict(arrowstyle="->", color=PALETTE["navy"]),
        fontsize=9, fontweight="bold", parse_math=False,
        bbox=dict(boxstyle="round", facecolor="#ECFDF5", edgecolor=PALETTE["green"]),
    )
    axes[1, 1].yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    axes[1, 1].set_title("Retention Playbook Gains Curve (Ranked by Expected ARR at Risk)")
    axes[1, 1].set_xlabel("Number of Active Accounts Targeted (Highest $ Risk First)")
    axes[1, 1].set_ylabel("Cumulative Dollars ($)")
    axes[1, 1].legend(loc="lower right", fontsize=8.5)

    fig.suptitle("Leakage-Free Churn Prediction & Financial Retention ROI", fontsize=14, fontweight="bold", color=PALETTE["navy"], y=1.01)
    plt.tight_layout()
    p4 = viz_dir / "04_churn_model_and_risk_roi.png"
    fig.savefig(p4, dpi=300, bbox_inches="tight")
    plt.close(fig)
    saved.append(p4)

    # ------------------------------------------------------------------
    # 5. COHORT RETENTION (LOGO & NRR HEATMAPS)
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(2, 1, figsize=(16, 11.5))
    sub_logo = logo_ret.iloc[36:54, :13]  # 2023-01 to 2024-06 cohorts across months 0..12
    sub_nrr = nrr_ret.iloc[36:54, :13]
    sns.heatmap(sub_logo, annot=True, fmt=".0f", cmap="YlGn", vmin=70, vmax=100, ax=axes[0], cbar_kws={"label": "Logo Retention %"})
    axes[0].set_title("Calendar-Accurate Logo Retention by Cohort (%) — 2023–2024 Cohorts")
    axes[0].set_xlabel("Months Since Signup")
    axes[0].set_ylabel("Signup Cohort")

    sns.heatmap(sub_nrr, annot=True, fmt=".0f", cmap="RdYlGn", center=100, vmin=75, vmax=112, ax=axes[1], cbar_kws={"label": "Net Revenue Retention %"})
    axes[1].set_title("Net Revenue Retention (NRR %) by Cohort — Expansion Offsets Churn (>100% Green)")
    axes[1].set_xlabel("Months Since Signup")
    axes[1].set_ylabel("Signup Cohort")

    fig.suptitle("Cohort Survival & Net Dollar Retention Diagnostics", fontsize=14, fontweight="bold", color=PALETTE["navy"], y=1.01)
    plt.tight_layout()
    p5 = viz_dir / "05_cohort_retention_and_ltv.png"
    fig.savefig(p5, dpi=300, bbox_inches="tight")
    plt.close(fig)
    saved.append(p5)

    # ------------------------------------------------------------------
    # 6. UNIT ECONOMICS, COGS DECOMPOSITION & AR LEAKAGE
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(1, 3, figsize=(19, 6.2))
    # Panel A: LTV(GP):CAC vs Payback
    offsets = {
        "Mid-Market": (0, 14),
        "Startup": (-8, -22),
        "Small Business": (18, -20),
        "Enterprise": (0, 14),
    }
    for _, r in seg_econ.iterrows():
        axes[0].scatter(r["gm_cac_payback_months"], r["ltv_gp_to_cac"], s=r["current_arr"] / 12000, alpha=0.82, edgecolors=PALETTE["navy"], lw=1.5)
        axes[0].annotate(
            f"{r['segment']}\n({r['ltv_gp_to_cac']:.1f}x | {r['gm_cac_payback_months']:.1f}m)",
            (r["gm_cac_payback_months"], r["ltv_gp_to_cac"]),
            textcoords="offset points", xytext=offsets.get(r["segment"], (0, 12)), ha="center", fontsize=8.5, fontweight="bold",
        )
    axes[0].axhline(3.0, color=PALETTE["green"], ls="--", lw=1.2, label="3.0x SaaS LTV:CAC Benchmark")
    axes[0].set_xlim(2.0, 5.0)
    axes[0].set_ylim(4.5, 9.2)
    axes[0].set_title("Unit Economics: LTV(GP):CAC vs Payback (Size=ARR)")
    axes[0].set_xlabel("Gross-Margin-Adjusted CAC Payback (Months)")
    axes[0].set_ylabel("Gross-Profit LTV : CAC Ratio")
    axes[0].legend(loc="lower left", fontsize=8.5)

    # Panel B: COGS % Breakdown by Segment
    seg_c = seg_econ.copy()
    seg_c["host_pct"] = seg_c["cogs_hosting"] / seg_c["realized_revenue"] * 100
    seg_c["supp_pct"] = seg_c["cogs_support"] / seg_c["realized_revenue"] * 100
    seg_c["fee_pct"] = seg_c["cogs_payment_fees"] / seg_c["realized_revenue"] * 100
    x_c = np.arange(len(seg_c))
    axes[1].bar(x_c, seg_c["host_pct"], label="Cloud Hosting %", color=PALETTE["blue"], width=0.55)
    axes[1].bar(x_c, seg_c["supp_pct"], bottom=seg_c["host_pct"], label="Support Ops %", color=PALETTE["amber"], width=0.55)
    axes[1].bar(x_c, seg_c["fee_pct"], bottom=seg_c["host_pct"] + seg_c["supp_pct"], label="Payment Fees %", color=PALETTE["red"], width=0.55)
    axes[1].set_xticks(x_c)
    axes[1].set_xticklabels(seg_c["segment"], rotation=15, ha="right", fontweight="bold")
    axes[1].set_ylabel("% of Recognized Revenue")
    axes[1].set_ylim(0, 34)
    for i, (_, r) in enumerate(seg_c.iterrows()):
        tot_cogs_pct = r["host_pct"] + r["supp_pct"] + r["fee_pct"]
        axes[1].text(i, tot_cogs_pct + 0.6, f"COGS {tot_cogs_pct:.1f}%\n(GM {r['gross_margin_pct']:.1f}%)", ha="center", fontsize=8, fontweight="bold")
    axes[1].set_title("COGS Cost Structure & Gross Margin Drag")
    axes[1].legend(loc="upper left", fontsize=8)

    # Panel C: AR Payment Leakage & Fee Drag
    ar_ord = ar_sum.sort_values("written_off_revenue", ascending=True)
    y_a = np.arange(len(ar_ord))
    axes[2].barh(y_a - 0.17, ar_ord["processing_fees"], height=0.32, color=PALETTE["amber"], label="Processing Fees ($)")
    axes[2].barh(y_a + 0.17, ar_ord["written_off_revenue"], height=0.32, color=PALETTE["red"], label="Written-Off Leakage ($)")
    axes[2].set_yticks(y_a)
    axes[2].set_yticklabels(ar_ord["payment_method"], fontweight="bold")
    axes[2].xaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    axes[2].set_xlim(0, max(ar_ord["processing_fees"].max(), ar_ord["written_off_revenue"].max()) * 1.32)
    for i, (_, r) in enumerate(ar_ord.iterrows()):
        axes[2].text(r["processing_fees"] + 8000, i - 0.17, f"${r['processing_fees']/1e3:.0f}K ({r['fee_drag_pct']:.2f}%)", va="center", fontsize=8)
        axes[2].text(r["written_off_revenue"] + 8000, i + 0.17, f"${r['written_off_revenue']/1e3:.0f}K ({r['failure_rate_pct']:.1f}% fail)", va="center", fontsize=8)
    axes[2].set_title("Oracle AR Subledger: Fee Drag vs Write-Off Leakage")
    axes[2].legend(loc="lower right", fontsize=8)

    fig.suptitle("Unit Economics, Margin Drivers & Working Capital Leakage", fontsize=14, fontweight="bold", color=PALETTE["navy"], y=1.02)
    plt.tight_layout()
    p6 = viz_dir / "06_unit_economics_and_ar_leakage.png"
    fig.savefig(p6, dpi=300, bbox_inches="tight")
    plt.close(fig)
    saved.append(p6)

    # ------------------------------------------------------------------
    # 7. RFM & K-MEANS BEHAVIORAL CLUSTERS
    # ------------------------------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(17, 6.2))
    rfm_ord = rfm_sum.sort_values("total_arr", ascending=True)
    axes[0].barh(rfm_ord["rfm_segment"], rfm_ord["total_arr"], color=PALETTE["blue"], alpha=0.88)
    axes[0].xaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    axes[0].set_xlim(0, rfm_ord["total_arr"].max() * 1.35)
    for i, (_, r) in enumerate(rfm_ord.iterrows()):
        axes[0].text(r["total_arr"] + 80000, i, f"${r['total_arr']/1e6:.2f}M ({int(r['accounts']):,} accts)", va="center", fontsize=8.5, fontweight="bold")
    axes[0].set_title("Active ARR Concentration by RFM Tier")

    cl_ord = cl_sum.sort_values("total_arr", ascending=True)
    cl_colors = [PALETTE["red"] if "Friction" in n else (PALETTE["navy"] if "Enterprise" in n else PALETTE["teal"]) for n in cl_ord["cluster_name"]]
    axes[1].barh(cl_ord["cluster_name"], cl_ord["total_arr"], color=cl_colors, alpha=0.88)
    axes[1].xaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
    axes[1].set_xlim(0, cl_ord["total_arr"].max() * 1.42)
    for i, (_, r) in enumerate(cl_ord.iterrows()):
        axes[1].text(
            r["total_arr"] + 120000,
            i,
            f"${r['total_arr']/1e6:.2f}M | Usage {r['avg_usage']:.0f} | Trend {r['avg_usage_trend']:+.1f}",
            va="center", fontsize=8.5, fontweight="bold",
        )
    axes[1].set_title(f"K-Means Behavioral Clusters (k={len(cl_sum)}, Silhouette={fin_results['silhouette_sweep'].sort_values('silhouette', ascending=False).iloc[0]['silhouette']:.3f})")

    fig.suptitle("Customer Value & Behavioral Segmentation", fontsize=14, fontweight="bold", color=PALETTE["navy"], y=1.02)
    plt.tight_layout()
    p7 = viz_dir / "07_rfm_and_kmeans_segmentation.png"
    fig.savefig(p7, dpi=300, bbox_inches="tight")
    plt.close(fig)
    saved.append(p7)

    return saved
