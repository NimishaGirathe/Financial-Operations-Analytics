"""Automated financial accounting, SQL reconciliation, and ML integrity tests."""

from __future__ import annotations

import sqlite3
import unittest

import openpyxl
import pandas as pd

from src.churn_modeling import LEAKED_COLUMNS, NUMERIC_FEATURES
from src.config import BASE_DIR, DATA_DIR, ORACLE_EPM_DIR, OUTPUT_DIR, VIZ_DIR
from src.sql_warehouse import DB_PATH, run_sql_queries


class TestFinancialIntegrity(unittest.TestCase):
    """Verify accounting identities, zero ML leakage, SQL reconciliation, and outputs."""

    def test_mrr_waterfall_identity(self) -> None:
        kpis = pd.read_csv(DATA_DIR / "fact_monthly_kpis.csv")
        self.assertEqual(len(kpis), 60)
        reconstructed = (
            kpis["opening_mrr"]
            + kpis["new_mrr"]
            + kpis["expansion_mrr"]
            - kpis["contraction_mrr"]
            - kpis["churned_mrr"]
        )
        max_diff = (reconstructed - kpis["ending_mrr"]).abs().max()
        self.assertLess(max_diff, 0.05, f"MRR bridge drifted by {max_diff}")

        # Next month's opening MRR must equal prior month's ending MRR
        open_next = kpis["opening_mrr"].iloc[1:].reset_index(drop=True)
        end_prev = kpis["ending_mrr"].iloc[:-1].reset_index(drop=True)
        self.assertLess((open_next - end_prev).abs().max(), 0.05)

    def test_cohort_retention_zero_nan_step_bugs(self) -> None:
        logo = pd.read_csv(OUTPUT_DIR / "cohort_logo_retention_pct.csv", index_col=0)
        nrr = pd.read_csv(OUTPUT_DIR / "cohort_nrr_retention_pct.csv", index_col=0)
        # Month 0 retention must equal 100.0% for every cohort
        self.assertTrue((logo["0"].round(1) == 100.0).all())
        self.assertTrue((nrr["0"].round(1) == 100.0).all())
        # Verify leap-year Feb-to-Mar cohort transitions (2020-02 and 2021-02) have valid Month 1 values
        self.assertTrue(pd.notna(logo.loc["2020-02", "1"]))
        self.assertTrue(pd.notna(logo.loc["2021-02", "1"]))

    def test_churn_zero_leakage_and_active_only_scoring(self) -> None:
        # Feature list must contain zero leaked post-churn columns
        self.assertTrue(set(NUMERIC_FEATURES).isdisjoint(LEAKED_COLUMNS))

        dim = pd.read_csv(DATA_DIR / "dim_customers.csv")
        active_ids = set(dim.loc[dim["is_churned"] == 0, "customer_id"])
        churned_ids = set(dim.loc[dim["is_churned"] == 1, "customer_id"])

        all_scored = pd.read_csv(OUTPUT_DIR / "all_active_churn_scores.csv")
        at_risk = pd.read_csv(OUTPUT_DIR / "at_risk_customers.csv")

        # Every active account must be scored with zero dropped risk_tier NaNs
        self.assertEqual(set(all_scored["customer_id"]), active_ids)
        self.assertEqual(all_scored["risk_tier"].isna().sum(), 0)
        # At-risk export must have zero already-churned customers
        self.assertTrue(set(at_risk["customer_id"]).isdisjoint(churned_ids))

        # Calibrated AUC must be realistic and well below leaked 1.0000
        comp = pd.read_csv(OUTPUT_DIR / "churn_model_comparison.csv")
        self.assertTrue((comp["Holdout_ROC_AUC"] < 0.99).all())
        self.assertTrue((comp["Holdout_ROC_AUC"] > 0.80).all())

    def test_sql_warehouse_reconciliation(self) -> None:
        self.assertTrue(DB_PATH.exists(), "SQLite warehouse DB missing")
        sql_res = run_sql_queries(DB_PATH)
        self.assertEqual(len(sql_res), 5)

        mrr_sql = sql_res["01_mrr_waterfall_and_nrr"]
        kpis = pd.read_csv(DATA_DIR / "fact_monthly_kpis.csv")
        self.assertLess((mrr_sql["ending_mrr"] - kpis["ending_mrr"]).abs().max(), 0.05)

        gl_sql = sql_res["03_gl_variance_and_unit_economics"]
        gl_py = pd.read_csv(OUTPUT_DIR / "gl_variance_fy24.csv")
        gl_py["account_code"] = gl_py["account_code"].astype(str)
        merged = gl_sql.merge(gl_py, on="account_code")
        self.assertLess((merged["fy24_actual"] - merged["Actual"]).abs().max(), 0.05)

    def test_oracle_epm_and_deliverables_exist(self) -> None:
        xlsx_path = ORACLE_EPM_DIR / "Essbase_SmartView_FPA_Workbook.xlsx"
        self.assertTrue(xlsx_path.exists())
        wb = openpyxl.load_workbook(xlsx_path, data_only=False)
        self.assertEqual(
            wb.sheetnames,
            [
                "Executive_PL_Summary",
                "SmartView_AdHoc_Grid",
                "FY25_Scenario_Planner",
                "AR_Collections_Leakage",
                "Cube_Fact_Extract",
            ],
        )
        # Verify Executive_PL_Summary uses live Excel formulas (not hardcoded numbers)
        self.assertTrue(str(wb["Executive_PL_Summary"]["G5"].value).startswith("="))
        self.assertTrue(str(wb["FY25_Scenario_Planner"]["C9"].value).startswith("="))

        self.assertTrue((OUTPUT_DIR / "Financial_Operations_Executive_Dashboard.html").exists())
        self.assertTrue((BASE_DIR / "Financial_Operations_Analytics.pdf").exists())
        self.assertEqual(len(list(VIZ_DIR.glob("*.png"))), 7)


if __name__ == "__main__":
    unittest.main()
