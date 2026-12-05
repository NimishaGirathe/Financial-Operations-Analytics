# Financial Operations Analytics: SaaS Revenue Forecasting, Churn Risk & FP&A Reporting (Python, SQL, Oracle Essbase & Smart View)

![Executive Dashboard](visualizations/01_executive_overview_dashboard.png)

> **Project Deliverables:** [Executive PDF Report](Financial_Operations_Analytics.pdf) | [Interactive HTML Dashboard](outputs/Financial_Operations_Executive_Dashboard.html) | [Smart View FP&A Workbook](oracle_epm/Essbase_SmartView_FPA_Workbook.xlsx) | [Jupyter Notebook](Financial_Operations_Analytics.ipynb)

---

## Executive Summary

This project analyzes five years of financial, billing, and customer health data for a B2B SaaS business (`5,000` accounts and **`$19.97M` in annual recurring revenue**) to explain a **`$316.6K` revenue shortfall against budget** and build a financial plan for the year ahead.

**Mid-Market** accounts generate the strongest profitability (**85% gross margin**), **Enterprise** accounts drive account expansion (**105.6% net revenue retention**), and a time-series forecast projects **`$22.9M` in 2025 revenue**. At the same time, a leakage-free churn model identifies **`$150K` in saveable revenue** across the top `250` at-risk accounts (a **300% return on outreach cost**), and shifting recurring Credit Card payments toward ACH saves **`$157K`** in fees and failed-payment losses. Next, these models and the Oracle Essbase/Smart View workbook can be connected directly to live ERP billing feeds and customer success alerts.

---

## Business Problem

By the end of 2024, the company reached `$19.97M` in annual recurring revenue (ARR), yet operating profit fell short of the annual budget. Finance and leadership needed clear, practical answers to four questions:

1. **Why did we miss budget?** Which revenue lines fell short, and which operating costs went over plan?
2. **Where should we invest?** Which customer segments actually pay back their acquisition costs and generate healthy margins?
3. **Where are we leaking cash?** How much revenue is lost to failed payments and gateway fees?
4. **Who is likely to cancel next?** Which active customers need outreach before renewal, and what revenue range should Finance plan for next year?

---

## Methodology

- **Financial Data & Accounting Checks:** Organized customer, billing, and general ledger records into five clean tables and verified that monthly recurring revenue reconciles cleanly (`Opening + New + Expansion - Downgrades - Churn = Ending`).
- **SQL Analysis:** Loaded the records into a SQL database to calculate monthly revenue bridges, cohort retention by signup month, budget variances, and failed payment rates.
- **Profitability & Unit Economics:** Measured true gross margin by segment after subtracting cloud hosting, customer support, and payment processing fees, then compared customer lifetime value against acquisition cost.
- **Revenue Forecasting & Scenarios:** Tested four forecasting methods (SARIMAX, Prophet, Holt-Winters, and a SaaS driver model) on historical data to pick the most accurate model, then built Base, Upside, and Downside scenarios for 2025.
- **Churn Prediction & Segmentation:** Trained machine learning models strictly on past customer behavior (usage trends, support tickets, NPS, and failed payments, with zero future data leakage) to score active customers at risk of canceling, alongside RFM and K-Means grouping.
- **Oracle Essbase & Smart View Reporting:** Built an Essbase cube outline, calculation script, MDX queries, Oracle ERP account mapping, and a formula-driven Excel workbook formatted like a Smart View P&L and scenario planner.

---

## Skills

- **SQL:** CTEs, window functions (`LAG`, rolling `SUM() OVER`), multi-table joins, `CASE` logic, and cohort indexing in SQLite.
- **Oracle EPM, Essbase & Financial Systems:** Essbase cube design (`Account`, `Period`, `Years`, `Scenario`, `Entity`, `Segment`), calculation scripts (`FIX`, `AGG`, `CALC TWOPASS`), MDX queries, Smart View ad-hoc P&L grids, Oracle Fusion ERP subledger-to-GL mapping, and dynamic formula-based Excel workbooks (`openpyxl` with `SUMIFS` and `IFERROR`).
- **Financial Analysis & FP&A:** MRR bridges, Gross & Net Revenue Retention (GRR/NRR), unit economics (`LTV:CAC`, CAC payback), COGS breakdown, budget variance analysis (Favorable/Unfavorable), 3-scenario planning, and payment fee/dunning analysis.
- **Python & Machine Learning:** `pandas`, `numpy`, `statsmodels` (SARIMAX, Holt-Winters), `prophet`, `scikit-learn` (Random Forest, Gradient Boosting, Logistic Regression, K-Means, probability calibration), `xgboost`, `lightgbm`, and automated `unittest` checks.
- **Reporting & Visualization:** Interactive HTML dashboard (`plotly`), 4-page executive PDF report, and 300-DPI charts (`matplotlib`, `seaborn`).

---

## Results & Business Recommendations

### What the Data Showed

- **Budget Miss Driven by Base Revenue & Hosting Costs:** 2024 net revenue (`$17.11M`) missed budget by `$316.6K`, and Cost of Goods Sold ran `$114.1K` over plan (mostly cloud hosting), partially offset by `$58.6K` in sales and marketing savings.
- **Mid-Market & Enterprise Carry the Business:** Mid-Market delivers the highest gross margin (`85%`) and best return on acquisition cost (`7.8x` LTV:CAC, `3-month` payback). Enterprise is the only segment growing through upgrades (`105.6%` annual net revenue retention). Startups have the highest churn (`25.7%`) and lowest margin (`73.3%`).
- **2025 Revenue Outlook:** SARIMAX was the most accurate forecast model (`0.67%` error on 2024 actuals). Based on retention and growth drivers, 2025 revenue is projected between **`$22.0M` (Downside)**, **`$22.9M` (Base)**, and **`$23.6M` (Upside)**.
- **Proactive Churn Retention:** Using past behavior alone, the calibrated churn model (`0.94` ROC-AUC) flags `366` high-risk active accounts. Focusing outreach on the top `250` highest-dollar risk accounts can protect roughly **`$150K` in ARR** for `$37.5K` in outreach cost (`300%` ROI).
- **Avoidable Billing Losses:** Credit Card payments cost nearly `3%` in processing fees and fail more than twice as often as ACH transfers (`5.4%` vs. `2.5%`).

### Recommendations for Stakeholders

- **Finance (FP&A):** Plan 2025 spending around the `$22.9M` Base forecast, keep the `$22.0M` Downside scenario as the hiring guardrail, and tie cloud hosting budgets directly to active user growth.
- **Sales & Marketing:** Shift growth budget toward Mid-Market and Enterprise expansion plays. For smaller Startup accounts, encourage annual upfront billing to protect margins.
- **Customer Success:** Prioritize outreach to the top `250` active accounts flagged for falling usage, rising support tickets, and upcoming renewals.
- **Billing & Treasury:** Offer incentives for recurring Credit Card customers to switch to ACH autopay and send automated payment reminders 15 days before renewal. Shifting 40% of Credit Card billing to ACH saves an estimated **`$157K`** in fees and failed-payment write-offs.

---

## Next Steps & Limitations

### Limitations

- **Simulated Data:** Because real company financials are confidential, all `5,000` customer accounts and transactions were generated synthetically to mirror realistic SaaS and Oracle ERP behavior.
- **Offline Essbase & Smart View Files:** Because this project was built without a live Oracle Cloud EPM or Essbase server connection, the cube outline, calc scripts, MDX queries, and Excel workbook serve as ready-to-connect templates rather than live server refreshes.
- **Simplified Operating Costs:** Profit calculations focus on Gross Profit minus customer acquisition costs and do not include R&D, general overhead, or taxes.

### Next Steps

- Connect the SQL pipeline and Essbase cube templates directly to live Oracle Fusion ERP billing and general ledger feeds.
- Upgrade churn scoring from a 6-month snapshot to time-to-cancel survival curves so Customer Success knows *when* an account is likely to leave, not just *if*.
- Pull actual cloud infrastructure usage logs per customer to measure hosting margins down to the individual account level.

---

## Project Files & Quickstart

```text
Financial-Operations-Analytics/
├── data/                         # Customer, billing, MRR, and GL tables
├── sql/                          # 5 SQL analysis queries
├── src/                          # Modular Python pipeline
├── oracle_epm/                   # Essbase cube outline, calc script, MDX & Smart View Excel workbook
├── outputs/                      # Forecast tables, risk lists & interactive HTML dashboard
├── visualizations/               # 7 executive charts (PNG)
├── tests/                        # Automated financial & data integrity tests
├── Financial_Operations_Analytics.ipynb   # Executed walkthrough notebook
├── Financial_Operations_Analytics.pdf     # 4-page executive report
├── run_pipeline.py               # Single-command pipeline runner
└── requirements.txt
```

```bash
git clone https://github.com/NimishaGirathe/Financial-Operations-Analytics.git
cd Financial-Operations-Analytics
pip install -r requirements.txt
python3 run_pipeline.py
python3 -m unittest discover -s tests -v
```
