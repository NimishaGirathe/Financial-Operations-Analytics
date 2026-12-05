"""Interactive Plotly HTML executive dashboard and multi-page PDF board deck generator."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from matplotlib.backends.backend_pdf import PdfPages
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import seaborn as sns

from src.config import BASE_DIR, DATA_DIR, OUTPUT_DIR
from src.visualizations import PALETTE, _apply_style, _fmt_millions


def build_interactive_html_dashboard(
    fin_results: Dict[str, object],
    fc_results: Dict[str, object],
    churn_results: Dict[str, object],
    out_path: Path = OUTPUT_DIR / "Financial_Operations_Executive_Dashboard.html",
) -> Path:
    """Build a self-contained interactive Plotly HTML executive dashboard."""
    out_path.parent.mkdir(parents=True, exist_ok=True)

    kpis = pd.read_csv(DATA_DIR / "fact_monthly_kpis.csv").sort_values("year_month").reset_index(drop=True)
    seg_econ = fin_results["segment_economics"]
    gl_var = fin_results["gl_variance_fy24"]
    ar_sum = fin_results["ar_payment_summary"]
    fy25_scen = fc_results["fy25_scenarios"]
    risk_sum = churn_results["risk_summary"]
    top_risk = churn_results["at_risk_customers"].head(15)
    roi_sum = churn_results["roi_summary"]

    latest = kpis.iloc[-1]
    fy24_rev = float(kpis[kpis["year_month"] >= "2024-01"]["recognized_revenue"].sum())
    fy25_base_rev = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Base"]["recognized_revenue"].sum())
    ent_nrr = float(seg_econ.loc[seg_econ["segment"] == "Enterprise", "fy24_ann_nrr_pct"].iloc[0])

    fig = make_subplots(
        rows=3,
        cols=2,
        subplot_titles=(
            "Monthly Recognized Revenue & FY25 FP&A Scenarios",
            "FY2024 MRR Waterfall Bridge ($)",
            "Segment Active ARR ($M) & Annualized NRR (%)",
            "FY24 Oracle GL Profit Variance vs Budget ($K)",
            "Oracle AR Payment Method Friction (Fees + Write-Offs $K)",
            "Active Base Expected ARR at Risk by Churn Tier",
        ),
        specs=[
            [{"type": "xy"}, {"type": "waterfall"}],
            [{"secondary_y": True}, {"type": "xy"}],
            [{"type": "xy"}, {"type": "xy"}],
        ],
        vertical_spacing=0.11,
        horizontal_spacing=0.09,
    )

    # 1. Revenue & FY25 Scenarios
    fig.add_trace(
        go.Scatter(
            x=kpis["year_month"], y=kpis["recognized_revenue"],
            name="Historical Revenue", mode="lines", line=dict(color=PALETTE["navy"], width=2.8),
            hovertemplate="%{x}: $%{y:,.0f}<extra></extra>",
        ),
        row=1, col=1,
    )
    for scen, clr, dash in [
        ("Forecast_Upside", PALETTE["green"], "dash"),
        ("Forecast_Base", PALETTE["blue"], "solid"),
        ("Forecast_Downside", PALETTE["red"], "dash"),
    ]:
        s_df = fy25_scen[fy25_scen["scenario"] == scen]
        fig.add_trace(
            go.Scatter(
                x=s_df["year_month"], y=s_df["recognized_revenue"],
                name=scen.replace("_", " "), mode="lines+markers",
                line=dict(color=clr, width=2.3, dash=dash),
                hovertemplate="%{x}: $%{y:,.0f}<extra></extra>",
            ),
            row=1, col=1,
        )

    # 2. FY24 MRR Waterfall
    fy24_m = kpis[kpis["year_month"] >= "2024-01"]
    open_24 = float(fy24_m.iloc[0]["opening_mrr"])
    new_24 = float(fy24_m["new_mrr"].sum())
    exp_24 = float(fy24_m["expansion_mrr"].sum())
    con_24 = -float(fy24_m["contraction_mrr"].sum())
    ch_24 = -float(fy24_m["churned_mrr"].sum())
    end_24 = float(fy24_m.iloc[-1]["ending_mrr"])
    fig.add_trace(
        go.Waterfall(
            name="FY24 MRR Bridge",
            orientation="v",
            measure=["absolute", "relative", "relative", "relative", "relative", "total"],
            x=["Open FY24", "+ New MRR", "+ Expansion", "- Contraction", "- Churn", "Close FY24"],
            y=[open_24, new_24, exp_24, con_24, ch_24, 0],
            text=[f"${v/1e3:+,.0f}K" if i not in (0, 5) else f"${v/1e6:.2f}M" for i, v in enumerate([open_24, new_24, exp_24, con_24, ch_24, end_24])],
            textposition="outside",
            increasing=dict(marker=dict(color=PALETTE["teal"])),
            decreasing=dict(marker=dict(color=PALETTE["red"])),
            totals=dict(marker=dict(color=PALETTE["navy"])),
        ),
        row=1, col=2,
    )

    # 3. Segment ARR & Annualized NRR
    fig.add_trace(
        go.Bar(
            x=seg_econ["segment"], y=seg_econ["current_arr"] / 1e6,
            name="Current ARR ($M)", marker_color=PALETTE["blue"],
            text=[f"${v/1e6:.2f}M" for v in seg_econ["current_arr"]], textposition="auto",
        ),
        row=2, col=1, secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=seg_econ["segment"], y=seg_econ["fy24_ann_nrr_pct"],
            name="FY24 Ann. NRR (%)", mode="lines+markers+text",
            text=[f"{v:.1f}%" for v in seg_econ["fy24_ann_nrr_pct"]], textposition="top center",
            line=dict(color=PALETTE["amber"], width=3), marker=dict(size=9),
        ),
        row=2, col=1, secondary_y=True,
    )

    # 4. Oracle GL Variance Profit Impact
    gl_leaf = gl_var[gl_var["account_code"].isin(["40100", "40200", "40300", "51100", "51200", "51300", "61100"])].copy()
    gl_leaf["profit_impact"] = np.where(gl_leaf["account_code"].str.startswith("4"), gl_leaf["variance_amt"], -gl_leaf["variance_amt"])
    gl_leaf = gl_leaf.sort_values("profit_impact")
    fig.add_trace(
        go.Bar(
            x=gl_leaf["profit_impact"] / 1e3, y=gl_leaf["account_name"],
            orientation="h", name="GL Profit Variance ($K)",
            marker_color=[PALETTE["green"] if v >= 0 else PALETTE["red"] for v in gl_leaf["profit_impact"]],
            text=[f"${v/1e3:+.1f}K" for v in gl_leaf["profit_impact"]], textposition="auto",
        ),
        row=2, col=2,
    )

    # 5. AR Payment Method Friction
    fig.add_trace(
        go.Bar(x=ar_sum["payment_method"], y=ar_sum["processing_fees"] / 1e3, name="Processing Fees ($K)", marker_color=PALETTE["amber"]),
        row=3, col=1,
    )
    fig.add_trace(
        go.Bar(x=ar_sum["payment_method"], y=ar_sum["written_off_revenue"] / 1e3, name="Written-Off Leakage ($K)", marker_color=PALETTE["red"]),
        row=3, col=1,
    )

    # 6. Churn Risk Tiers
    fig.add_trace(
        go.Bar(
            x=risk_sum["risk_tier"].astype(str), y=risk_sum["expected_arr_at_risk"] / 1e3,
            name="Expected ARR at Risk ($K)",
            marker_color=[PALETTE["green"], PALETTE["blue"], PALETTE["amber"], PALETTE["red"]],
            text=[f"${v/1e3:.0f}K ({int(n)} accts)" for v, n in zip(risk_sum["expected_arr_at_risk"], risk_sum["active_accounts"])],
            textposition="auto",
        ),
        row=3, col=2,
    )

    fig.update_layout(
        height=1150,
        title=dict(
            text=(
                f"<b>SaaS Financial Operations & Oracle EPM Executive Dashboard</b><br>"
                f"<sup>Dec 2024 ARR: ${latest['arr']/1e6:.2f}M | FY24 Rev: ${fy24_rev/1e6:.2f}M | "
                f"Gross Margin: {latest['gross_margin_pct']:.1f}% | Enterprise NRR: {ent_nrr:.1f}% | "
                f"FY25 Base Plan: ${fy25_base_rev/1e6:.2f}M | Top-250 Churn ROI: {roi_sum['top250_roi_pct']:.0f}%</sup>"
            ),
            x=0.5,
        ),
        template="plotly_white",
        barmode="stack",
        legend=dict(orientation="h", yanchor="bottom", y=-0.09, xanchor="center", x=0.5),
        margin=dict(t=100, b=110, l=70, r=40),
    )

    # Append Top 15 High-Priority Active At-Risk Accounts HTML table cleanly below chart
    chart_html = fig.to_html(full_html=False, include_plotlyjs="cdn")
    table_html = top_risk[
        ["customer_id", "segment", "plan", "payment_method", "annual_arr", "usage_score", "usage_trend_3m", "tickets_last_3m", "churn_probability", "expected_arr_at_risk", "risk_tier"]
    ].to_html(index=False, classes="risk-table", float_format=lambda x: f"{x:,.2f}")

    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>SaaS Financial Operations & FP&A Executive Dashboard</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 24px 36px; background: #f8fafc; color: #0f172a; }}
    .card {{ background: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 20px 24px; margin-bottom: 24px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); }}
    h2 {{ color: #1b365d; margin-top: 0; font-size: 18px; }}
    .risk-table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    .risk-table th {{ background: #1b365d; color: #ffffff; text-align: left; padding: 8px 10px; }}
    .risk-table td {{ padding: 7px 10px; border-bottom: 1px solid #e2e8f0; }}
    .risk-table tr:nth-child(even) {{ background: #f8fafc; }}
  </style>
</head>
<body>
  <div class="card">{chart_html}</div>
  <div class="card">
    <h2>Top 15 Active Accounts Ranked by Calibrated Expected ARR at Risk (Dec 2024 Snapshot)</h2>
    <p style="color:#475569;font-size:13px;">Scored using leakage-free 5-fold sigmoid-calibrated Random Forest (Holdout ROC-AUC {roi_sum['calibrated_holdout_roc_auc']:.4f}, Brier {roi_sum['calibrated_brier_score']:.4f}). Zero already-churned accounts included.</p>
    {table_html}
  </div>
</body>
</html>"""
    out_path.write_text(full_html, encoding="utf-8")
    return out_path


def build_executive_pdf_report(
    fin_results: Dict[str, object],
    fc_results: Dict[str, object],
    churn_results: Dict[str, object],
    pdf_path: Path = BASE_DIR / "Financial_Operations_Analytics.pdf",
) -> Path:
    """Create a crisp 4-page executive PDF board deck via Matplotlib PdfPages."""
    _apply_style()
    kpis = pd.read_csv(DATA_DIR / "fact_monthly_kpis.csv").sort_values("year_month").reset_index(drop=True)
    kpis["date"] = pd.to_datetime(kpis["year_month"] + "-01")
    seg_econ = fin_results["segment_economics"]
    gl_var = fin_results["gl_variance_fy24"]
    ar_sum = fin_results["ar_payment_summary"]
    nrr_ret = fin_results["nrr_retention_pct"]
    fy25_scen = fc_results["fy25_scenarios"].copy()
    fy25_scen["date"] = pd.to_datetime(fy25_scen["year_month"] + "-01")
    bench = fc_results["benchmark"]
    risk_sum = churn_results["risk_summary"]
    feat_imp = churn_results["feature_importance"]
    roi_sum = churn_results["roi_summary"]

    latest = kpis.iloc[-1]
    fy24_rev = float(kpis[kpis["year_month"] >= "2024-01"]["recognized_revenue"].sum())
    fy25_base = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Base"]["recognized_revenue"].sum())
    fy25_up = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Upside"]["recognized_revenue"].sum())
    fy25_dn = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Downside"]["recognized_revenue"].sum())

    with PdfPages(pdf_path) as pdf:
        # --------------------------------------------------------------
        # PAGE 1: Executive Financial Summary & Revenue Forecast
        # --------------------------------------------------------------
        fig = plt.figure(figsize=(14, 8.5))
        gs = fig.add_gridspec(3, 2, height_ratios=[0.5, 1.35, 0.55], hspace=0.45, wspace=0.25)

        ax_h = fig.add_subplot(gs[0, :])
        ax_h.axis("off")
        ax_h.text(0.0, 0.78, "SAAS FINANCIAL OPERATIONS & ORACLE EPM EXECUTIVE REPORT", fontsize=15, fontweight="bold", color=PALETTE["navy"])
        ax_h.text(0.0, 0.45, "Page 1 of 4 | Executive Performance Summary, MRR Bridge & FY25 Scenario Outlook", fontsize=10, color=PALETTE["slate"])

        k_items = [
            ("Ending ARR", f"${latest['arr']/1e6:.2f}M"),
            ("FY24 Recognized Rev", f"${fy24_rev/1e6:.2f}M"),
            ("Gross Margin", f"{latest['gross_margin_pct']:.1f}%"),
            ("FY25 Base Plan", f"${fy25_base/1e6:.2f}M"),
            ("Active Accounts", f"{int(latest['active_customers']):,}"),
        ]
        for idx, (lbl, val) in enumerate(k_items):
            x0 = idx * 0.20
            ax_h.add_patch(plt.Rectangle((x0, 0.02), 0.185, 0.34, facecolor="#EFF6FF", edgecolor=PALETTE["blue"], lw=1.2, transform=ax_h.transAxes))
            ax_h.text(x0 + 0.092, 0.27, lbl, ha="center", va="center", fontsize=8.5, color=PALETTE["slate"], fontweight="bold", transform=ax_h.transAxes)
            ax_h.text(x0 + 0.092, 0.10, val, ha="center", va="center", fontsize=12, color=PALETTE["navy"], fontweight="bold", transform=ax_h.transAxes)

        ax1 = fig.add_subplot(gs[1, 0])
        ax1.plot(kpis["date"], kpis["recognized_revenue"], color=PALETTE["navy"], lw=2.2, label="FY20–FY24 Actual")
        for scen, clr in [("Forecast_Upside", PALETTE["green"]), ("Forecast_Base", PALETTE["blue"]), ("Forecast_Downside", PALETTE["red"])]:
            sdf = fy25_scen[fy25_scen["scenario"] == scen]
            ax1.plot(sdf["date"], sdf["recognized_revenue"], color=clr, lw=2.0, ls="--", label=scen.replace("_", " "))
        ax1.yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
        ax1.xaxis.set_major_locator(mdates.MonthLocator(interval=12))
        ax1.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax1.set_title("Historical Revenue & FY25 FP&A Scenarios")
        ax1.legend(fontsize=8, loc="upper left")

        ax2 = fig.add_subplot(gs[1, 1])
        fy24_m = kpis[kpis["year_month"] >= "2024-01"]
        open_24, new_24, exp_24 = float(fy24_m.iloc[0]["opening_mrr"]), float(fy24_m["new_mrr"].sum()), float(fy24_m["expansion_mrr"].sum())
        con_24, ch_24, end_24 = -float(fy24_m["contraction_mrr"].sum()), -float(fy24_m["churned_mrr"].sum()), float(fy24_m.iloc[-1]["ending_mrr"])
        labels_w = ["Open\nFY24", "+New", "+Expan.", "-Contr.", "-Churn", "Close\nFY24"]
        bottoms = [0, open_24, open_24 + new_24, open_24 + new_24 + exp_24 + con_24, open_24 + new_24 + exp_24 + con_24 + ch_24, 0]
        heights = [open_24, new_24, exp_24, abs(con_24), abs(ch_24), end_24]
        clrs = [PALETTE["slate"], PALETTE["blue"], PALETTE["teal"], PALETTE["amber"], PALETTE["red"], PALETTE["navy"]]
        bars = ax2.bar(labels_w, heights, bottom=bottoms, color=clrs, width=0.58)
        for b, bt, h, v in zip(bars, bottoms, heights, [open_24, new_24, exp_24, con_24, ch_24, end_24]):
            ax2.text(b.get_x() + b.get_width() / 2, bt + h + 25000, f"${v/1e3:+.0f}K" if v not in (open_24, end_24) else f"${v/1e6:.2f}M", ha="center", fontsize=8, fontweight="bold")
        ax2.set_ylim(0, end_24 * 1.18)
        ax2.yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
        ax2.set_title("FY2024 MRR Waterfall Bridge")

        ax_note = fig.add_subplot(gs[2, :])
        ax_note.axis("off")
        note = (
            f"Executive Takeaway: ARR reached ${latest['arr']/1e6:.2f}M (+{((end_24/open_24)-1)*100:.1f}% YoY MRR growth in FY24) at {latest['gross_margin_pct']:.1f}% gross margin. "
            f"SARIMAX (1,1,1)x(0,1,1,12) validated at {bench.iloc[0]['MAPE_pct']:.2f}% FY24 holdout MAPE (Ljung-Box p={fc_results['diagnostics']['sarimax_ljungbox_p']:.2f}). "
            f"FY25 driver-based projections span ${fy25_dn/1e6:.2f}M (Downside) to ${fy25_up/1e6:.2f}M (Upside), with Base Plan at ${fy25_base/1e6:.2f}M."
        )
        ax_note.text(0.0, 0.5, note, fontsize=9.5, va="center", wrap=True, bbox=dict(boxstyle="round,pad=0.6", facecolor="#F8FAFC", edgecolor="#CBD5E1"))
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        # --------------------------------------------------------------
        # PAGE 2: Segment Unit Economics & Cohort Net Revenue Retention
        # --------------------------------------------------------------
        fig = plt.figure(figsize=(14, 8.5))
        gs = fig.add_gridspec(2, 2, height_ratios=[0.95, 1.35], hspace=0.42, wspace=0.25)

        ax1 = fig.add_subplot(gs[0, 0])
        seg_s = seg_econ.sort_values("fy24_ann_nrr_pct", ascending=True)
        y_s = np.arange(len(seg_s))
        ax1.barh(y_s - 0.17, seg_s["fy24_ann_grr_pct"], height=0.32, color=PALETTE["slate"], label="Annualized GRR %")
        ax1.barh(y_s + 0.17, seg_s["fy24_ann_nrr_pct"], height=0.32, color=PALETTE["teal"], label="Annualized NRR %")
        ax1.axvline(100, color=PALETTE["navy"], ls="--", lw=1.2)
        ax1.set_yticks(y_s)
        ax1.set_yticklabels(seg_s["segment"], fontweight="bold")
        ax1.set_xlim(78, 113)
        for i, (_, r) in enumerate(seg_s.iterrows()):
            ax1.text(r["fy24_ann_nrr_pct"] + 0.4, i + 0.17, f"{r['fy24_ann_nrr_pct']:.1f}%", va="center", fontsize=8, fontweight="bold")
        ax1.set_title("FY24 Annualized GRR vs NRR by Segment")
        ax1.legend(fontsize=8, loc="lower right")

        ax2 = fig.add_subplot(gs[0, 1])
        ax2.axis("off")
        tbl_df = seg_econ[["segment", "active_accounts", "current_arr", "gross_margin_pct", "avg_cac", "ltv_gp_to_cac", "gm_cac_payback_months"]].copy()
        tbl_df["current_arr"] = tbl_df["current_arr"].map(lambda v: f"${v/1e6:.2f}M")
        tbl_df["avg_cac"] = tbl_df["avg_cac"].map(lambda v: f"${v:,.0f}")
        tbl_df["gross_margin_pct"] = tbl_df["gross_margin_pct"].map(lambda v: f"{v:.1f}%")
        tbl_df["ltv_gp_to_cac"] = tbl_df["ltv_gp_to_cac"].map(lambda v: f"{v:.2f}x")
        tbl_df["gm_cac_payback_months"] = tbl_df["gm_cac_payback_months"].map(lambda v: f"{v:.1f}m")
        tbl_df.columns = ["Segment", "Active", "ARR", "GM %", "CAC", "LTV:CAC", "Payback"]
        tbl = ax2.table(
            cellText=tbl_df.values,
            colLabels=tbl_df.columns,
            colWidths=[0.24, 0.11, 0.13, 0.11, 0.13, 0.14, 0.12],
            loc="center",
            cellLoc="center",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(8.5)
        tbl.scale(1.0, 1.65)
        for (row_i, col_i), cell in tbl.get_celld().items():
            if row_i == 0:
                cell.set_facecolor(PALETTE["navy"])
                cell.set_text_props(color="white", fontweight="bold")
        ax2.set_title("Segment Unit Economics & CAC Payback Summary", pad=6)

        ax3 = fig.add_subplot(gs[1, :])
        sns.heatmap(nrr_ret.iloc[42:54, :13], annot=True, fmt=".0f", cmap="RdYlGn", center=100, vmin=80, vmax=112, ax=ax3, cbar_kws={"label": "NRR %"})
        ax3.set_title("Calendar-Accurate Cohort Net Revenue Retention (NRR %) — 2023H2–2024H1 Cohorts")
        ax3.set_xlabel("Months Since Signup")
        ax3.set_ylabel("Signup Cohort")

        fig.suptitle("Page 2 of 4 | Segment Unit Economics & Cohort Retention", fontsize=13, fontweight="bold", color=PALETTE["navy"], y=0.98)
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        # --------------------------------------------------------------
        # PAGE 3: Oracle EPM GL Variance & AR Payment Leakage
        # --------------------------------------------------------------
        fig = plt.figure(figsize=(14, 8.5))
        gs = fig.add_gridspec(2, 2, hspace=0.38, wspace=0.28)

        ax1 = fig.add_subplot(gs[0, :])
        gl_leaf = gl_var[gl_var["account_code"].isin(["40100", "40200", "40300", "51100", "51200", "51300", "61100"])].copy()
        gl_leaf["profit_impact"] = np.where(gl_leaf["account_code"].str.startswith("4"), gl_leaf["variance_amt"], -gl_leaf["variance_amt"])
        gl_leaf = gl_leaf.sort_values("profit_impact")
        ax1.barh(gl_leaf["account_name"], gl_leaf["profit_impact"], color=[PALETTE["green"] if v >= 0 else PALETTE["red"] for v in gl_leaf["profit_impact"]], height=0.55)
        ax1.axvline(0, color="#1E293B", lw=1)
        ax1.xaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
        ax1.set_xlim(gl_leaf["profit_impact"].min() * 1.32, max(gl_leaf["profit_impact"].max(), 50000) * 1.45)
        for i, (_, r) in enumerate(gl_leaf.iterrows()):
            v = r["profit_impact"]
            ax1.text(v + (-6000 if v < 0 else 6000), i, f"${v/1e3:+.1f}K ({r['variance_status']})", va="center", ha="right" if v < 0 else "left", fontsize=8.5, fontweight="bold")
        ax1.set_title("FY24 Oracle Fusion GL Actual vs Budget Profit Impact (Essbase FINOPS.SaaS_PL)")

        ax2 = fig.add_subplot(gs[1, 0])
        ar_o = ar_sum.sort_values("written_off_revenue", ascending=True)
        y_a = np.arange(len(ar_o))
        ax2.barh(y_a - 0.17, ar_o["processing_fees"], height=0.32, color=PALETTE["amber"], label="Processing Fees")
        ax2.barh(y_a + 0.17, ar_o["written_off_revenue"], height=0.32, color=PALETTE["red"], label="Written-Off Leakage")
        ax2.set_yticks(y_a)
        ax2.set_yticklabels(ar_o["payment_method"], fontweight="bold")
        ax2.xaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
        ax2.set_xlim(0, ar_o["processing_fees"].max() * 1.32)
        for i, (_, r) in enumerate(ar_o.iterrows()):
            ax2.text(r["processing_fees"] + 6000, i - 0.17, f"${r['processing_fees']/1e3:.0f}K ({r['fee_drag_pct']:.2f}%)", va="center", fontsize=8)
            ax2.text(r["written_off_revenue"] + 6000, i + 0.17, f"${r['written_off_revenue']/1e3:.0f}K", va="center", fontsize=8)
        ax2.set_title("AR Payment Friction: Gateway Fees vs Write-Offs")
        ax2.legend(fontsize=8)

        ax3 = fig.add_subplot(gs[1, 1])
        ax3.axis("off")
        cc_row = ar_sum[ar_sum["payment_method"] == "Credit Card"].iloc[0]
        ach_row = ar_sum[ar_sum["payment_method"] == "ACH"].iloc[0]
        epm_text = (
            "Oracle EPM / Smart View Integration & Treasury Insights\n"
            "-------------------------------------------------------\n"
            "1. Essbase Cube (FINOPS.SaaS_PL): Reconciles FY20-FY25 GL\n"
            "   actuals, FY24 Budget, and FY25 3-scenario FP&A plans.\n"
            "2. FY24 Budget Variance: Net Revenue missed AOP by -$316.6K\n"
            "   (-1.82%), partially cushioned by +$58.6K S&M savings.\n"
            f"3. AR Treasury Opportunity: Credit Card carries {cc_row['fee_drag_pct']:.2f}% fee drag\n"
            f"   and {cc_row['failure_rate_pct']:.2f}% failure rate vs ACH ({ach_row['fee_drag_pct']:.2f}% fee, {ach_row['failure_rate_pct']:.2f}% fail).\n"
            "   Migrating 40% of recurring Card volume to ACH cuts gateway\n"
            "   costs and involuntary churn simultaneously."
        )
        ax3.text(0.02, 0.5, epm_text, va="center", fontsize=9.5, family="monospace", bbox=dict(boxstyle="round,pad=0.6", facecolor="#F8FAFC", edgecolor="#CBD5E1"))

        fig.suptitle("Page 3 of 4 | Oracle GL Budget Variance & Working Capital Leakage", fontsize=13, fontweight="bold", color=PALETTE["navy"], y=0.98)
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        # --------------------------------------------------------------
        # PAGE 4: Leakage-Free Churn Exposure & Retention Action Plan
        # --------------------------------------------------------------
        fig = plt.figure(figsize=(14, 8.5))
        gs = fig.add_gridspec(2, 2, hspace=0.38, wspace=0.25)

        ax1 = fig.add_subplot(gs[0, 0])
        top_f = feat_imp.head(8).sort_values("perm_importance_auc")
        ax1.barh(top_f["feature"], top_f["perm_importance_auc"], color=PALETTE["blue"])
        ax1.set_title("Top Behavioral Churn Drivers (Permutation AUC Drop)")

        ax2 = fig.add_subplot(gs[0, 1])
        ax2.bar(risk_sum["risk_tier"].astype(str), risk_sum["expected_arr_at_risk"], color=[PALETTE["green"], PALETTE["blue"], PALETTE["amber"], PALETTE["red"]], width=0.55)
        ax2.yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_millions))
        for i, (_, r) in enumerate(risk_sum.iterrows()):
            ax2.text(i, r["expected_arr_at_risk"] + 5000, f"${r['expected_arr_at_risk']/1e3:.0f}K\n({int(r['active_accounts']):,})", ha="center", fontsize=8, fontweight="bold")
        ax2.set_ylim(0, risk_sum["expected_arr_at_risk"].max() * 1.25)
        ax2.set_title("Active Base Calibrated Expected ARR at Risk")

        ax3 = fig.add_subplot(gs[1, :])
        ax3.axis("off")
        rec_text = (
            "Strategic Action Plan for Finance, RevOps & Customer Success\n"
            "---------------------------------------------------------------------------------------------------\n"
            f"• Target Top-250 At-Risk Accounts (ROI {roi_sum['top250_roi_pct']:.0f}%): Deploying $37.5K in CS save playbooks ($150/acct) across\n"
            f"  accounts flagged with usage decline & upcoming renewals protects an estimated ${roi_sum['top250_expected_saved_arr']:,.0f} in ARR.\n"
            "• Double Down on Mid-Market (85.0% GM, 7.78x LTV:CAC) & Enterprise (105.6% Ann. NRR): Allocate incremental FY25\n"
            "  S&M budget toward Mid-Market/Enterprise expansion motion while tightening Startup payback guardrails.\n"
            "• Treasury & Billing Automation: Shift recurring SMB/Mid-Market Credit Card accounts onto ACH autopay and deploy\n"
            "  pre-dunning alerts 15 days prior to renewal to curb involuntary write-offs ($364K cumulative leakage)."
        )
        ax3.text(0.01, 0.5, rec_text, va="center", fontsize=9.8, parse_math=False, bbox=dict(boxstyle="round,pad=0.8", facecolor="#EFF6FF", edgecolor=PALETTE["navy"]))

        fig.suptitle("Page 4 of 4 | Churn Risk Stratification & Strategic Recommendations", fontsize=13, fontweight="bold", color=PALETTE["navy"], y=0.98)
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

    return pdf_path
