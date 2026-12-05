"""Oracle Essbase, Smart View & Fusion ERP EPM integration artifacts and Excel workbook builder."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd

from src.config import DATA_DIR, GL_ACCOUNTS, ORACLE_EPM_DIR, OUTPUT_DIR


def export_essbase_metadata(out_dir: Path = ORACLE_EPM_DIR) -> None:
    """Export Essbase cube outline JSON, Calc Script (.csc), MDX queries, and Oracle ERP mapping."""
    out_dir.mkdir(parents=True, exist_ok=True)

    outline = {
        "application": "FINOPS",
        "cube": "SaaS_PL",
        "storage_type": "BSO_Hybrid",
        "description": "SaaS Financial Operations & FP&A Cube linking Oracle Fusion AR/GL to Revenue, COGS, and SaaS KPIs",
        "dimensions": [
            {
                "name": "Account",
                "type": "Accounts",
                "members": [
                    {"name": "Operating_Contribution_Margin", "alias": "70000 - Operating Contribution Margin", "storage": "DynamicCalc", "formula": '"Gross_Profit" - "SM_CAC_Spend";'},
                    {"name": "Gross_Profit", "alias": "49000 - Gross Profit", "storage": "DynamicCalc", "unary_op": "+", "formula": '"Net_Recognized_Revenue" - "Total_COGS";'},
                    {"name": "Net_Recognized_Revenue", "alias": "40000 - Net Recognized Revenue", "storage": "DynamicCalc", "unary_op": "+", "children": [
                        {"name": "40100_Gross_Sub_Revenue", "alias": "40100 - Gross Subscription & New ARR", "storage": "StoreData", "unary_op": "+"},
                        {"name": "40200_Expansion_Revenue", "alias": "40200 - Expansion & Seat Upgrades", "storage": "StoreData", "unary_op": "+"},
                        {"name": "40300_Billing_Leakage", "alias": "40300 - Billing Leakage & Write-Offs", "storage": "StoreData", "unary_op": "+"},
                    ]},
                    {"name": "Total_COGS", "alias": "51000 - Total COGS", "storage": "DynamicCalc", "unary_op": "-", "children": [
                        {"name": "51100_COGS_Hosting", "alias": "51100 - Cloud Infra & Hosting", "storage": "StoreData", "unary_op": "+"},
                        {"name": "51200_COGS_Support", "alias": "51200 - Customer Support Ops", "storage": "StoreData", "unary_op": "+"},
                        {"name": "51300_COGS_Payment_Fees", "alias": "51300 - Payment Gateway & Bank Fees", "storage": "StoreData", "unary_op": "+"},
                    ]},
                    {"name": "61100_SM_CAC_Spend", "alias": "61100 - Sales & Marketing (CAC)", "storage": "StoreData", "unary_op": "-"},
                    {"name": "Gross_Margin_Pct", "storage": "DynamicCalc", "two_pass": True, "formula": '@CALCMODE(CELL); ("Gross_Profit" / "Net_Recognized_Revenue") * 100;'},
                    {"name": "Ending_MRR", "storage": "StoreData", "time_balance": "Last"},
                    {"name": "ARR", "storage": "DynamicCalc", "two_pass": True, "formula": '"Ending_MRR" * 12;'},
                    {"name": "Monthly_NRR_Pct", "storage": "DynamicCalc", "two_pass": True, "formula": '(("Opening_MRR" + "Expansion_MRR" - "Contraction_MRR" - "Churned_MRR") / "Opening_MRR") * 100;'},
                ],
            },
            {"name": "Period", "type": "Time", "hierarchy": {"YearTotal": {"Q1": ["Jan", "Feb", "Mar"], "Q2": ["Apr", "May", "Jun"], "Q3": ["Jul", "Aug", "Sep"], "Q4": ["Oct", "Nov", "Dec"]}}},
            {"name": "Years", "members": ["FY20", "FY21", "FY22", "FY23", "FY24", "FY25"]},
            {"name": "Scenario", "members": ["Actual", "Budget", "Forecast_Base", "Forecast_Upside", "Forecast_Downside", "Var_Act_vs_Bud", "Var_Pct"]},
            {"name": "Entity", "hierarchy": {"Total_Global": {"North_America": ["NA_US_01", "NA_CA_02"], "EMEA": ["EMEA_UK_03", "EMEA_DE_04", "EMEA_FR_05"], "APAC": ["APAC_AU_06", "APAC_SG_07"]}}},
            {"name": "Segment", "members": ["Total_Segments", "Enterprise", "Mid-Market", "Small Business", "Startup"]},
        ],
    }
    (out_dir / "essbase_cube_outline.json").write_text(json.dumps(outline, indent=2), encoding="utf-8")

    calc_script = """/* ============================================================================
 * Essbase BSO Calculation Script: FINOPS.SaaS_PL
 * Purpose: Aggregate subledger actuals & forecasts across Entity/Segment,
 *          recalculate SaaS Two-Pass ratios, and compute Actual vs Budget variances.
 * ============================================================================ */
SET UPDATECALC OFF;
SET AGGMISSG ON;
SET CACHE HIGH;

FIX ("FY24", "FY25", @RELATIVE("Total_Global", 0), @RELATIVE("Total_Segments", 0))
    /* 1. Roll up Period quarters and sparse Entity/Segment hierarchies */
    CALC DIM ("Period");
    AGG ("Entity", "Segment");

    /* 2. Compute FP&A Actual vs Budget Dollar and Percentage Variance */
    "Var_Act_vs_Bud" = "Actual" - "Budget";
    "Var_Pct" = @VARPER("Actual", "Budget");
ENDFIX

/* 3. Two-Pass recalculation for non-additive SaaS KPIs & Margins at parent levels */
FIX ("FY24", "FY25")
    CALC TWOPASS;
ENDFIX
"""
    (out_dir / "essbase_calc_scripts.csc").write_text(calc_script, encoding="utf-8")

    mdx_queries = """-- ============================================================================
-- Essbase ASO / Hybrid MDX Queries for Smart View & Executive Reporting
-- ============================================================================

-- Query 1: FY24 Quarterly P&L Actual vs Budget by Customer Segment
SELECT
    { [Scenario].[Actual], [Scenario].[Budget], [Scenario].[Var_Act_vs_Bud], [Scenario].[Var_Pct] } ON COLUMNS,
    NON EMPTY CrossJoin(
        { [Segment].[Enterprise], [Segment].[Mid-Market], [Segment].[Small Business], [Segment].[Startup] },
        { [Account].[Net_Recognized_Revenue], [Account].[Total_COGS], [Account].[Gross_Profit], [Account].[Gross_Margin_Pct], [Account].[Operating_Contribution_Margin] }
    ) ON ROWS
FROM [FINOPS].[SaaS_PL]
WHERE ( [Years].[FY24], [Period].[YearTotal], [Entity].[Total_Global] );

-- Query 2: FY25 Base vs Upside vs Downside Scenario Bridge by Quarter
SELECT
    { [Period].[Q1], [Period].[Q2], [Period].[Q3], [Period].[Q4], [Period].[YearTotal] } ON COLUMNS,
    CrossJoin(
        { [Scenario].[Forecast_Base], [Scenario].[Forecast_Upside], [Scenario].[Forecast_Downside] },
        { [Account].[Net_Recognized_Revenue], [Account].[Gross_Profit], [Account].[Operating_Contribution_Margin] }
    ) ON ROWS
FROM [FINOPS].[SaaS_PL]
WHERE ( [Years].[FY25], [Entity].[Total_Global], [Segment].[Total_Segments] );
"""
    (out_dir / "mdx_queries.mdx").write_text(mdx_queries, encoding="utf-8")

    erp_mapping = pd.DataFrame([
        {"oracle_erp_source_table": "RA_CUSTOMER_TRX_ALL", "subledger_event": "New Subscription / Recurring Invoice", "transaction_filter": "transaction_type IN ('New', 'Recurring')", "debit_account": "12100 - Accounts Receivable", "credit_account": "40100 - Gross Subscription Revenue", "essbase_member": "40100_Gross_Sub_Revenue"},
        {"oracle_erp_source_table": "RA_CUSTOMER_TRX_ALL", "subledger_event": "Seat / Tier Expansion Upsell", "transaction_filter": "transaction_type = 'Expansion'", "debit_account": "12100 - Accounts Receivable", "credit_account": "40200 - Expansion Revenue", "essbase_member": "40200_Expansion_Revenue"},
        {"oracle_erp_source_table": "AR_ADJUSTMENTS_ALL", "subledger_event": "Failed Payment Write-Off / Bad Debt", "transaction_filter": "billing_status = 'Written-Off'", "debit_account": "40300 - Billing Leakage & Write-Offs", "credit_account": "12100 - Accounts Receivable", "essbase_member": "40300_Billing_Leakage"},
        {"oracle_erp_source_table": "GL_JE_LINES (Usage Allocation)", "subledger_event": "Cloud Infrastructure & Seat Hosting", "transaction_filter": "is_active = 1", "debit_account": "51100 - COGS Cloud Hosting", "credit_account": "21200 - Accrued Cloud Infra", "essbase_member": "51100_COGS_Hosting"},
        {"oracle_erp_source_table": "GL_JE_LINES (Service Cloud)", "subledger_event": "Customer Support Ticket Allocation", "transaction_filter": "support_tickets > 0", "debit_account": "51200 - COGS Support Ops", "credit_account": "21300 - Accrued Support Labor", "essbase_member": "51200_COGS_Support"},
        {"oracle_erp_source_table": "CE_STATEMENT_LINES (Cash Mgmt)", "subledger_event": "Merchant & Wire Gateway Fees", "transaction_filter": "processing_fee > 0", "debit_account": "51300 - COGS Payment Fees", "credit_account": "10100 - Cash Clearing", "essbase_member": "51300_COGS_Payment_Fees"},
        {"oracle_erp_source_table": "AP_INVOICES_ALL (GTM/CRM)", "subledger_event": "Customer Acquisition Spend (CAC)", "transaction_filter": "cohort_month = year_month", "debit_account": "61100 - OpEx S&M CAC", "credit_account": "20100 - Accounts Payable", "essbase_member": "61100_SM_CAC_Spend"},
    ])
    erp_mapping.to_csv(out_dir / "oracle_erp_gl_mapping.csv", index=False)


def build_smartview_workbook(out_dir: Path = ORACLE_EPM_DIR) -> Path:
    """Create a dynamic formula-driven Smart View-style FP&A Excel workbook."""
    out_dir.mkdir(parents=True, exist_ok=True)
    gl_df = pd.read_csv(DATA_DIR / "fact_gl_actuals_vs_budget.csv")
    gl_df["account_code"] = gl_df["account_code"].astype(str)
    fy25_scen = pd.read_csv(OUTPUT_DIR / "forecast_fy25_scenarios.csv")
    seg_econ = pd.read_csv(OUTPUT_DIR / "segment_economics.csv")
    ar_sum = pd.read_csv(OUTPUT_DIR / "ar_payment_summary.csv")
    kpis = pd.read_csv(DATA_DIR / "fact_monthly_kpis.csv")

    # Build Cube_Fact_Extract combining FY24 Actual/Budget + FY25 Scenario Forecasts (Total_Segments level for FY25)
    mo_to_q = {
        "Jan": "Q1", "Feb": "Q1", "Mar": "Q1",
        "Apr": "Q2", "May": "Q2", "Jun": "Q2",
        "Jul": "Q3", "Aug": "Q3", "Sep": "Q3",
        "Oct": "Q4", "Nov": "Q4", "Dec": "Q4",
    }
    gl_clean = gl_df.copy()
    gl_clean["quarter"] = gl_clean["period"].map(mo_to_q)
    gl_clean = gl_clean[
        ["scenario", "year", "period", "quarter", "year_month", "entity_code", "region", "segment", "account_code", "account_name", "amount"]
    ]

    wb = openpyxl.Workbook()
    # Styles matching Oracle Smart View / Corporate FP&A formatting
    navy_fill = PatternFill("solid", fgColor="1B365D")
    pov_fill = PatternFill("solid", fgColor="D9E1F2")
    sub_fill = PatternFill("solid", fgColor="EDF2F8")
    total_fill = PatternFill("solid", fgColor="D6DCE4")
    input_fill = PatternFill("solid", fgColor="FFF2CC")
    fav_fill = PatternFill("solid", fgColor="E2EFDA")
    unfav_fill = PatternFill("solid", fgColor="FCE4D6")

    white_bold = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    hdr_dark = Font(name="Calibri", size=11, bold=True, color="1B365D")
    body_font = Font(name="Calibri", size=10, color="1F2937")
    bold_font = Font(name="Calibri", size=10, bold=True, color="111827")
    input_font = Font(name="Calibri", size=10, bold=True, color="0000FF")  # Blue = financial model input
    link_font = Font(name="Calibri", size=10, color="006100")  # Green = cross-sheet formula

    thin_side = Side(style="thin", color="D1D5DB")
    med_navy = Side(style="medium", color="1B365D")
    double_bottom = Side(style="double", color="1B365D")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    total_border = Border(top=thin_side, bottom=double_bottom)

    curr_fmt = "$#,##0;($#,##0);\"-\""
    pct_fmt = "0.0%"

    # ------------------------------------------------------------------
    # TAB 1: Executive_PL_Summary (Essbase Smart View FP&A View)
    # ------------------------------------------------------------------
    ws1 = wb.active
    ws1.title = "Executive_PL_Summary"
    ws1.views.sheetView[0].showGridLines = True

    ws1["A1"] = "ORACLE ESSBASE / SMART VIEW — EXECUTIVE P&L & FY25 FORECAST BRIDGE"
    ws1["A1"].font = Font(name="Calibri", size=14, bold=True, color="1B365D")
    ws1["A2"] = "POV: Cube=[FINOPS.SaaS_PL] | Entity=[Total_Global] | Segment=[Total_Segments] | Currency=[USD]"
    ws1["A2"].font = Font(name="Calibri", size=10, italic=True, color="374151")
    ws1["A2"].fill = pov_fill
    for c in range(1, 13):
        ws1.cell(2, c).fill = pov_fill

    headers_t1 = [
        "Account Code", "Essbase Account Hierarchy",
        "FY24 Q1 Act", "FY24 Q2 Act", "FY24 Q3 Act", "FY24 Q4 Act",
        "FY24 Actual", "FY24 Budget", "Var ($ Fav/Unfav)", "Var (%)", "Status",
        "FY25 Base Plan",
    ]
    for col_i, h in enumerate(headers_t1, start=1):
        cell = ws1.cell(4, col_i, h)
        cell.fill = navy_fill
        cell.font = white_bold
        cell.alignment = Alignment(horizontal="center" if col_i > 2 else "left", vertical="center", wrap_text=True)

    # Pre-compute FY25 Base totals by GL account from fy25_scen for clean linking on FY25_Scenario_Planner
    fy25_base_df = fy25_scen[fy25_scen["scenario"] == "Forecast_Base"]
    fy25_base_rev = float(fy25_base_df["recognized_revenue"].sum())
    fy25_base_cogs = float(fy25_base_df["total_cogs"].sum())
    fy25_base_sm = float(fy25_base_df["sm_cac_spend"].sum())

    pl_structure = [
        ("40100", "Gross Subscription & New ARR Revenue", "leaf", True),
        ("40200", "Expansion & Seat Upgrade Revenue", "leaf", True),
        ("40300", "Billing Leakage / Contraction & Write-Offs", "leaf", True),
        ("40000", "Net Recognized Revenue", "sum_rev", True),
        ("51100", "COGS - Cloud Infrastructure & Hosting", "leaf", False),
        ("51200", "COGS - Customer Support Operations", "leaf", False),
        ("51300", "COGS - Payment Gateway & Bank Fees", "leaf", False),
        ("51000", "Total Cost of Goods Sold (COGS)", "sum_cogs", False),
        ("49000", "Gross Profit", "gp", True),
        ("GM%", "Gross Margin (%)", "gm_pct", True),
        ("61100", "OpEx - Customer Acquisition (S&M / CAC)", "leaf", False),
        ("70000", "Operating Contribution Margin", "contrib", True),
        ("CM%", "Contribution Margin (%)", "cm_pct", True),
    ]

    last_fact_row = len(gl_clean) + 1
    row_map = {}
    for offset, (code, label, rtype, higher_is_better) in enumerate(pl_structure):
        r = 5 + offset
        row_map[code] = r
        ws1.cell(r, 1, code).font = bold_font if rtype != "leaf" else body_font
        ws1.cell(r, 2, label).font = bold_font if rtype != "leaf" else body_font

        quarters = ["Q1", "Q2", "Q3", "Q4"]
        if rtype == "leaf":
            for q_i, qtr in enumerate(quarters, start=3):
                f = (
                    f'=SUMIFS(Cube_Fact_Extract!$K$2:$K${last_fact_row},'
                    f'Cube_Fact_Extract!$A$2:$A${last_fact_row},"Actual",'
                    f'Cube_Fact_Extract!$B$2:$B${last_fact_row},"FY24",'
                    f'Cube_Fact_Extract!$D$2:$D${last_fact_row},"{qtr}",'
                    f'Cube_Fact_Extract!$I$2:$I${last_fact_row},$A{r})'
                )
                ws1.cell(r, q_i, f).font = link_font
            ws1.cell(r, 7, f"=SUM(C{r}:F{r})").font = bold_font
            ws1.cell(
                r,
                8,
                f'=SUMIFS(Cube_Fact_Extract!$K$2:$K${last_fact_row},'
                f'Cube_Fact_Extract!$A$2:$A${last_fact_row},"Budget",'
                f'Cube_Fact_Extract!$B$2:$B${last_fact_row},"FY24",'
                f'Cube_Fact_Extract!$I$2:$I${last_fact_row},$A{r})',
            ).font = link_font
        elif rtype == "sum_rev":
            for col_i in range(3, 9):
                col_l = get_column_letter(col_i)
                ws1.cell(r, col_i, f"=SUM({col_l}{row_map['40100']}:{col_l}{row_map['40300']})").font = bold_font
        elif rtype == "sum_cogs":
            for col_i in range(3, 9):
                col_l = get_column_letter(col_i)
                ws1.cell(r, col_i, f"=SUM({col_l}{row_map['51100']}:{col_l}{row_map['51300']})").font = bold_font
        elif rtype == "gp":
            for col_i in range(3, 9):
                col_l = get_column_letter(col_i)
                ws1.cell(r, col_i, f"={col_l}{row_map['40000']}-{col_l}{row_map['51000']}").font = bold_font
        elif rtype == "gm_pct":
            for col_i in range(3, 9):
                col_l = get_column_letter(col_i)
                ws1.cell(r, col_i, f"=IFERROR({col_l}{row_map['49000']}/{col_l}{row_map['40000']},0)").font = bold_font
        elif rtype == "contrib":
            for col_i in range(3, 9):
                col_l = get_column_letter(col_i)
                ws1.cell(r, col_i, f"={col_l}{row_map['49000']}-{col_l}{row_map['61100']}").font = bold_font
        elif rtype == "cm_pct":
            for col_i in range(3, 9):
                col_l = get_column_letter(col_i)
                ws1.cell(r, col_i, f"=IFERROR({col_l}{row_map['70000']}/{col_l}{row_map['40000']},0)").font = bold_font

        # Variance columns (I, J, K)
        if rtype in ("gm_pct", "cm_pct"):
            ws1.cell(r, 9, f"=G{r}-H{r}")
            ws1.cell(r, 10, f"=IFERROR((G{r}-H{r})/ABS(H{r}),0)")
            ws1.cell(r, 11, f'=IF(G{r}>=H{r},"Favorable","Unfavorable")')
        else:
            ws1.cell(r, 9, f"=G{r}-H{r}")
            ws1.cell(r, 10, f"=IFERROR((G{r}-H{r})/ABS(H{r}),0)")
            if higher_is_better:
                ws1.cell(r, 11, f'=IF(I{r}>=0,"Favorable","Unfavorable")')
            else:
                ws1.cell(r, 11, f'=IF(I{r}<=0,"Favorable","Unfavorable")')

        # Column L: FY25 Base Plan linked from FY25_Scenario_Planner
        if code == "40000":
            ws1.cell(r, 12, "=FY25_Scenario_Planner!G9")
        elif code == "51000":
            ws1.cell(r, 12, "=FY25_Scenario_Planner!G10")
        elif code == "49000":
            ws1.cell(r, 12, f"=L{row_map['40000']}-L{row_map['51000']}")
        elif code == "GM%":
            ws1.cell(r, 12, f"=IFERROR(L{row_map['49000']}/L{row_map['40000']},0)")
        elif code == "61100":
            ws1.cell(r, 12, "=FY25_Scenario_Planner!G12")
        elif code == "70000":
            ws1.cell(r, 12, f"=L{row_map['49000']}-L{row_map['61100']}")
        elif code == "CM%":
            ws1.cell(r, 12, f"=IFERROR(L{row_map['70000']}/L{row_map['40000']},0)")
        else:
            ws1.cell(r, 12, "")

        # Apply number formatting & row styling
        is_pct = rtype in ("gm_pct", "cm_pct")
        for col_i in range(1, 13):
            c = ws1.cell(r, col_i)
            c.border = total_border if code in ("40000", "49000", "70000") else cell_border
            if rtype in ("sum_rev", "sum_cogs", "gp", "contrib"):
                c.fill = total_fill if code in ("49000", "70000") else sub_fill
            if col_i in range(3, 10) or col_i == 12:
                c.number_format = pct_fmt if is_pct else curr_fmt
            elif col_i == 10:
                c.number_format = pct_fmt
            elif col_i == 11:
                c.alignment = Alignment(horizontal="center")

    # ------------------------------------------------------------------
    # TAB 2: SmartView_AdHoc_Grid (Segment Zoom-In + SaaS KPI Matrix)
    # ------------------------------------------------------------------
    ws2 = wb.create_sheet("SmartView_AdHoc_Grid")
    ws2["A1"] = "SMART VIEW AD-HOC RETRIEVAL — FY24 ACTUAL VS BUDGET BY SEGMENT & UNIT ECONOMICS"
    ws2["A1"].font = Font(name="Calibri", size=13, bold=True, color="1B365D")
    ws2["A2"] = "POV: Cube=[FINOPS.SaaS_PL] | Years=[FY24] | Period=[YearTotal] | Zoom-In=[Segment]"
    ws2["A2"].fill = pov_fill
    for c in range(1, 10):
        ws2.cell(2, c).fill = pov_fill

    seg_headers = [
        "Customer Segment", "FY24 Net Rev (Act)", "FY24 Net Rev (Bud)", "Rev Var ($)",
        "FY24 COGS (Act)", "FY24 Gross Profit (Act)", "Gross Margin %",
        "FY24 S&M CAC (Act)", "Contribution Margin (Act)",
    ]
    for ci, h in enumerate(seg_headers, start=1):
        c = ws2.cell(4, ci, h)
        c.fill = navy_fill
        c.font = white_bold
        c.alignment = Alignment(horizontal="center" if ci > 1 else "left", wrap_text=True)

    segments_list = ["Enterprise", "Mid-Market", "Small Business", "Startup"]
    for idx, seg in enumerate(segments_list):
        r = 5 + idx
        ws2.cell(r, 1, seg).font = bold_font
        # Net Rev Act = sum of 40100, 40200, 40300
        ws2.cell(
            r, 2,
            f'=SUMIFS(Cube_Fact_Extract!$K$2:$K${last_fact_row},Cube_Fact_Extract!$A$2:$A${last_fact_row},"Actual",Cube_Fact_Extract!$B$2:$B${last_fact_row},"FY24",Cube_Fact_Extract!$H$2:$H${last_fact_row},$A{r},Cube_Fact_Extract!$I$2:$I${last_fact_row},"40100")'
            f'+SUMIFS(Cube_Fact_Extract!$K$2:$K${last_fact_row},Cube_Fact_Extract!$A$2:$A${last_fact_row},"Actual",Cube_Fact_Extract!$B$2:$B${last_fact_row},"FY24",Cube_Fact_Extract!$H$2:$H${last_fact_row},$A{r},Cube_Fact_Extract!$I$2:$I${last_fact_row},"40200")'
            f'+SUMIFS(Cube_Fact_Extract!$K$2:$K${last_fact_row},Cube_Fact_Extract!$A$2:$A${last_fact_row},"Actual",Cube_Fact_Extract!$B$2:$B${last_fact_row},"FY24",Cube_Fact_Extract!$H$2:$H${last_fact_row},$A{r},Cube_Fact_Extract!$I$2:$I${last_fact_row},"40300")'
        ).font = link_font
        ws2.cell(
            r, 3,
            f'=SUMIFS(Cube_Fact_Extract!$K$2:$K${last_fact_row},Cube_Fact_Extract!$A$2:$A${last_fact_row},"Budget",Cube_Fact_Extract!$B$2:$B${last_fact_row},"FY24",Cube_Fact_Extract!$H$2:$H${last_fact_row},$A{r},Cube_Fact_Extract!$I$2:$I${last_fact_row},"40100")'
            f'+SUMIFS(Cube_Fact_Extract!$K$2:$K${last_fact_row},Cube_Fact_Extract!$A$2:$A${last_fact_row},"Budget",Cube_Fact_Extract!$B$2:$B${last_fact_row},"FY24",Cube_Fact_Extract!$H$2:$H${last_fact_row},$A{r},Cube_Fact_Extract!$I$2:$I${last_fact_row},"40200")'
            f'+SUMIFS(Cube_Fact_Extract!$K$2:$K${last_fact_row},Cube_Fact_Extract!$A$2:$A${last_fact_row},"Budget",Cube_Fact_Extract!$B$2:$B${last_fact_row},"FY24",Cube_Fact_Extract!$H$2:$H${last_fact_row},$A{r},Cube_Fact_Extract!$I$2:$I${last_fact_row},"40300")'
        ).font = link_font
        ws2.cell(r, 4, f"=B{r}-C{r}").font = body_font
        ws2.cell(
            r, 5,
            f'=SUMIFS(Cube_Fact_Extract!$K$2:$K${last_fact_row},Cube_Fact_Extract!$A$2:$A${last_fact_row},"Actual",Cube_Fact_Extract!$B$2:$B${last_fact_row},"FY24",Cube_Fact_Extract!$H$2:$H${last_fact_row},$A{r},Cube_Fact_Extract!$I$2:$I${last_fact_row},"51100")'
            f'+SUMIFS(Cube_Fact_Extract!$K$2:$K${last_fact_row},Cube_Fact_Extract!$A$2:$A${last_fact_row},"Actual",Cube_Fact_Extract!$B$2:$B${last_fact_row},"FY24",Cube_Fact_Extract!$H$2:$H${last_fact_row},$A{r},Cube_Fact_Extract!$I$2:$I${last_fact_row},"51200")'
            f'+SUMIFS(Cube_Fact_Extract!$K$2:$K${last_fact_row},Cube_Fact_Extract!$A$2:$A${last_fact_row},"Actual",Cube_Fact_Extract!$B$2:$B${last_fact_row},"FY24",Cube_Fact_Extract!$H$2:$H${last_fact_row},$A{r},Cube_Fact_Extract!$I$2:$I${last_fact_row},"51300")'
        ).font = link_font
        ws2.cell(r, 6, f"=B{r}-E{r}").font = bold_font
        ws2.cell(r, 7, f"=IFERROR(F{r}/B{r},0)").font = bold_font
        ws2.cell(
            r, 8,
            f'=SUMIFS(Cube_Fact_Extract!$K$2:$K${last_fact_row},Cube_Fact_Extract!$A$2:$A${last_fact_row},"Actual",Cube_Fact_Extract!$B$2:$B${last_fact_row},"FY24",Cube_Fact_Extract!$H$2:$H${last_fact_row},$A{r},Cube_Fact_Extract!$I$2:$I${last_fact_row},"61100")'
        ).font = link_font
        ws2.cell(r, 9, f"=F{r}-H{r}").font = bold_font
        for ci in range(1, 10):
            ws2.cell(r, ci).border = cell_border
            if ci in (2, 3, 4, 5, 6, 8, 9):
                ws2.cell(r, ci).number_format = curr_fmt
            elif ci == 7:
                ws2.cell(r, ci).number_format = pct_fmt

    # Total Row 9
    ws2.cell(9, 1, "Total_Segments").font = bold_font
    for ci in (2, 3, 4, 5, 6, 8, 9):
        col_l = get_column_letter(ci)
        ws2.cell(9, ci, f"=SUM({col_l}5:{col_l}8)").font = bold_font
        ws2.cell(9, ci).number_format = curr_fmt
    ws2.cell(9, 7, "=IFERROR(F9/B9,0)").font = bold_font
    ws2.cell(9, 7).number_format = pct_fmt
    for ci in range(1, 10):
        ws2.cell(9, ci).fill = total_fill
        ws2.cell(9, ci).border = total_border

    # SaaS Unit Economics Reference Table below row 12
    ws2["A12"] = "SAAS UNIT ECONOMICS & RETENTION BENCHMARKS BY SEGMENT (DEC 2024 SNAPSHOT)"
    ws2["A12"].font = hdr_dark
    ue_cols = ["Segment", "Active Accounts", "Current ARR", "Active ARPU", "Gross Margin %", "Avg CAC", "LTV (GP) : CAC", "CAC Payback (Mo)", "FY24 Ann. NRR %"]
    for ci, h in enumerate(ue_cols, start=1):
        c = ws2.cell(13, ci, h)
        c.fill = navy_fill
        c.font = white_bold
    for idx, row_ue in seg_econ.iterrows():
        r = 14 + idx
        vals = [
            row_ue["segment"], int(row_ue["active_accounts"]), float(row_ue["current_arr"]),
            float(row_ue["active_arpu"]), float(row_ue["gross_margin_pct"]) / 100.0,
            float(row_ue["avg_cac"]), float(row_ue["ltv_gp_to_cac"]), float(row_ue["gm_cac_payback_months"]),
            float(row_ue["fy24_ann_nrr_pct"]) / 100.0,
        ]
        for ci, val in enumerate(vals, start=1):
            c = ws2.cell(r, ci, val)
            c.font = body_font
            c.border = cell_border
            if ci in (3, 4, 6):
                c.number_format = curr_fmt
            elif ci in (5, 9):
                c.number_format = pct_fmt
            elif ci in (7, 8):
                c.number_format = "0.00"

    # ------------------------------------------------------------------
    # TAB 3: FY25_Scenario_Planner (Driver-Based FP&A Sensitivity Model)
    # ------------------------------------------------------------------
    ws3 = wb.create_sheet("FY25_Scenario_Planner")
    ws3["A1"] = "FY2025 DRIVER-BASED SCENARIO PLANNER (BASE / UPSIDE / DOWNSIDE)"
    ws3["A1"].font = Font(name="Calibri", size=13, bold=True, color="1B365D")
    ws3["A2"] = "Blue font cells = editable FP&A driver assumptions; P&L outputs recalculate dynamically via Excel formulas."
    ws3["A2"].font = Font(name="Calibri", size=10, italic=True, color="374151")

    ws3["A4"] = "Driver Assumptions (FY25)"
    ws3["A4"].font = hdr_dark
    for ci, h in enumerate(["Driver / Output Line", "FY24 Actual Base", "Base Plan", "Upside Case", "Downside Case"], start=1):
        c = ws3.cell(5, ci, h)
        c.fill = navy_fill
        c.font = white_bold

    dec24_arr = float(kpis.iloc[-1]["arr"])
    fy24_actual_rev = float(kpis[kpis["year_month"] >= "2024-01"]["recognized_revenue"].sum())
    fy24_actual_gm = float(kpis[kpis["year_month"] >= "2024-01"]["gross_profit"].sum() / fy24_actual_rev)

    # Row 6..8: Editable driver inputs (Base=0.22 growth, Upside=0.31, Downside=0.11; GM%; S&M% of Rev)
    # Calibrated directly to forecasting.py scenario outputs
    base_rev = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Base"]["recognized_revenue"].sum())
    up_rev = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Upside"]["recognized_revenue"].sum())
    dn_rev = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Downside"]["recognized_revenue"].sum())
    base_gm_f = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Base"]["gross_margin_pct"].mean() / 100.0)
    up_gm_f = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Upside"]["gross_margin_pct"].mean() / 100.0)
    dn_gm_f = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Downside"]["gross_margin_pct"].mean() / 100.0)
    base_sm_pct = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Base"]["sm_cac_spend"].sum() / base_rev)
    up_sm_pct = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Upside"]["sm_cac_spend"].sum() / up_rev)
    dn_sm_pct = float(fy25_scen[fy25_scen["scenario"] == "Forecast_Downside"]["sm_cac_spend"].sum() / dn_rev)

    drivers = [
        ("YoY Recognized Revenue Growth %", 0.0, base_rev / fy24_actual_rev - 1.0, up_rev / fy24_actual_rev - 1.0, dn_rev / fy24_actual_rev - 1.0),
        ("Target Gross Margin %", fy24_actual_gm, base_gm_f, up_gm_f, dn_gm_f),
        ("S&M (CAC) % of Net Revenue", float(kpis[kpis["year_month"] >= "2024-01"]["sm_cac_spend"].sum() / fy24_actual_rev), base_sm_pct, up_sm_pct, dn_sm_pct),
    ]
    for idx, (lbl, fy24_v, b_v, u_v, d_v) in enumerate(drivers):
        r = 6 + idx
        ws3.cell(r, 1, lbl).font = body_font
        ws3.cell(r, 2, fy24_v).font = body_font
        for ci, val in [(3, b_v), (4, u_v), (5, d_v)]:
            c = ws3.cell(r, ci, round(val, 4))
            c.font = input_font
            c.fill = input_fill
        for ci in range(2, 6):
            ws3.cell(r, ci).number_format = pct_fmt
            ws3.cell(r, ci).border = cell_border

    # Also store FY25 Base/Upside/Downside P&L block (rows 9-14) + link cell G9/G10/G12 for Executive_PL_Summary
    ws3["G5"] = "Active Base Plan Link"
    ws3["G5"].fill = navy_fill
    ws3["G5"].font = white_bold
    pnl_scen_rows = [
        (9, "FY25 Net Recognized Revenue", "=B9*(1+C6)", "=B9*(1+D6)", "=B9*(1+E6)", fy24_actual_rev, "=C9"),
        (10, "FY25 Total COGS", "=C9*(1-C7)", "=D9*(1-D7)", "=E9*(1-E7)", fy24_actual_rev * (1 - fy24_actual_gm), "=C10"),
        (11, "FY25 Gross Profit", "=C9-C10", "=D9-D10", "=E9-E10", "=B9-B10", "=C11"),
        (12, "FY25 S&M (CAC) Expense", "=C9*C8", "=D9*D8", "=E9*E8", "=B9*B8", "=C12"),
        (13, "FY25 Operating Contribution Margin", "=C11-C12", "=D11-D12", "=E11-E12", "=B11-B12", "=C13"),
        (14, "Upside vs Base Contribution Delta", "", "=D13-C13", "=E13-C13", "", ""),
    ]
    for r, lbl, f_base, f_up, f_dn, fy24_f, link_f in pnl_scen_rows:
        ws3.cell(r, 1, lbl).font = bold_font
        ws3.cell(r, 2, fy24_f).font = bold_font
        ws3.cell(r, 3, f_base).font = bold_font
        ws3.cell(r, 4, f_up).font = bold_font
        ws3.cell(r, 5, f_dn).font = bold_font
        if link_f:
            ws3.cell(r, 7, link_f).font = bold_font
            ws3.cell(r, 7).number_format = curr_fmt
            ws3.cell(r, 7).border = cell_border
        for ci in range(1, 6):
            c = ws3.cell(r, ci)
            c.border = total_border if r in (11, 13) else cell_border
            if r in (11, 13):
                c.fill = total_fill
            if ci >= 2:
                c.number_format = curr_fmt

    # ------------------------------------------------------------------
    # TAB 4: AR_Collections_Leakage (Payment & Dunning Treasury Model)
    # ------------------------------------------------------------------
    ws4 = wb.create_sheet("AR_Collections_Leakage")
    ws4["A1"] = "ORACLE AR SUBLEDGER — PAYMENT GATEWAY FEE DRAG & DUNNING LEAKAGE ANALYSIS"
    ws4["A1"].font = Font(name="Calibri", size=13, bold=True, color="1B365D")
    ar_headers = [
        "Payment Method", "Total Invoices", "Failure Rate %", "Dunning Recovery %",
        "Gross Billed ($)", "Processing Fees ($)", "Written-Off Leakage ($)",
        "Net Collected ($)", "Fee Drag %", "Total Friction % (Fees+Leakage)",
    ]
    for ci, h in enumerate(ar_headers, start=1):
        c = ws4.cell(3, ci, h)
        c.fill = navy_fill
        c.font = white_bold

    for idx, row_ar in ar_sum.iterrows():
        r = 4 + idx
        ws4.cell(r, 1, row_ar["payment_method"]).font = bold_font
        ws4.cell(r, 2, int(row_ar["total_invoices"]))
        ws4.cell(r, 3, float(row_ar["failure_rate_pct"]) / 100.0)
        ws4.cell(r, 4, float(row_ar["recovery_rate_pct"]) / 100.0)
        ws4.cell(r, 5, float(row_ar["gross_billed"]))
        ws4.cell(r, 6, float(row_ar["processing_fees"]))
        ws4.cell(r, 7, float(row_ar["written_off_revenue"]))
        ws4.cell(r, 8, f"=E{r}-F{r}-G{r}")
        ws4.cell(r, 9, f"=IFERROR(F{r}/E{r},0)")
        ws4.cell(r, 10, f"=IFERROR((F{r}+G{r})/E{r},0)")
        for ci in range(1, 11):
            c = ws4.cell(r, ci)
            c.border = cell_border
            if ci in (5, 6, 7, 8):
                c.number_format = curr_fmt
            elif ci in (3, 4, 9, 10):
                c.number_format = pct_fmt

    ws4.cell(8, 1, "Total AR Subledger").font = bold_font
    for ci in (2, 5, 6, 7, 8):
        col_l = get_column_letter(ci)
        ws4.cell(8, ci, f"=SUM({col_l}4:{col_l}7)").font = bold_font
        if ci >= 5:
            ws4.cell(8, ci).number_format = curr_fmt
    ws4.cell(8, 9, "=IFERROR(F8/E8,0)").font = bold_font
    ws4.cell(8, 9).number_format = pct_fmt
    ws4.cell(8, 10, "=IFERROR((F8+G8)/E8,0)").font = bold_font
    ws4.cell(8, 10).number_format = pct_fmt
    for ci in range(1, 11):
        ws4.cell(8, ci).fill = total_fill
        ws4.cell(8, ci).border = total_border

    # ------------------------------------------------------------------
    # TAB 5: Cube_Fact_Extract (Raw Essbase/Smart View Load Table)
    # ------------------------------------------------------------------
    ws5 = wb.create_sheet("Cube_Fact_Extract")
    headers_5 = list(gl_clean.columns)
    for ci, h in enumerate(headers_5, start=1):
        c = ws5.cell(1, ci, h)
        c.fill = navy_fill
        c.font = white_bold
    for r_idx, row_vals in enumerate(gl_clean.itertuples(index=False, name=None), start=2):
        for c_idx, val in enumerate(row_vals, start=1):
            ws5.cell(r_idx, c_idx, val)

    # Auto-fit column widths cleanly across tabs 1..4
    for ws in [ws1, ws2, ws3, ws4, ws5]:
        for col in ws.columns:
            col_letter = get_column_letter(col[0].column)
            max_len = max((len(str(cell.value or "")) for cell in col[:40]), default=10)
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 42)
        ws.freeze_panes = "C5" if ws.title in ("Executive_PL_Summary", "SmartView_AdHoc_Grid") else "A2"

    xlsx_path = out_dir / "Essbase_SmartView_FPA_Workbook.xlsx"
    wb.save(xlsx_path)
    return xlsx_path


if __name__ == "__main__":
    export_essbase_metadata()
    path = build_smartview_workbook()
    print(f"Generated Oracle EPM / Essbase / Smart View suite in {ORACLE_EPM_DIR}")
    print(f"Workbook saved: {path}")
