"""SQLite Financial Data Warehouse builder and SQL analytics executor."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Dict

import pandas as pd

from src.config import DATA_DIR, SQL_DIR

DB_PATH = DATA_DIR / "financial_warehouse.db"


def build_sqlite_warehouse(
    datasets: Dict[str, pd.DataFrame] | None = None,
    db_path: Path = DB_PATH,
) -> Path:
    """Load relational SaaS & Oracle GL/AR datasets into SQLite with indexes."""
    if datasets is None:
        table_names = [
            "dim_customers",
            "fact_transactions",
            "fact_mrr_movements",
            "fact_monthly_kpis",
            "fact_gl_actuals_vs_budget",
        ]
        datasets = {t: pd.read_csv(DATA_DIR / f"{t}.csv") for t in table_names}
    else:
        table_names = [
            "dim_customers",
            "fact_transactions",
            "fact_mrr_movements",
            "fact_monthly_kpis",
            "fact_gl_actuals_vs_budget",
        ]

    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    with sqlite3.connect(db_path) as conn:
        for t in table_names:
            datasets[t].to_sql(t, conn, if_exists="replace", index=False)

        conn.executescript(
            """
            CREATE INDEX idx_cust_segment ON dim_customers(segment);
            CREATE INDEX idx_cust_cohort ON dim_customers(cohort_month);
            CREATE INDEX idx_txn_cust_ym ON fact_transactions(customer_id, year_month);
            CREATE INDEX idx_txn_status ON fact_transactions(billing_status, payment_method);
            CREATE INDEX idx_mrr_ym_seg ON fact_mrr_movements(year_month, segment);
            CREATE INDEX idx_mrr_cust ON fact_mrr_movements(customer_id);
            CREATE INDEX idx_gl_scen_yr ON fact_gl_actuals_vs_budget(scenario, year, account_code);
            """
        )
    return db_path


def run_sql_queries(
    db_path: Path = DB_PATH, sql_dir: Path = SQL_DIR
) -> Dict[str, pd.DataFrame]:
    """Execute all curated SQL scripts and return named DataFrames."""
    results: Dict[str, pd.DataFrame] = {}
    sql_files = sorted(sql_dir.glob("*.sql"))
    with sqlite3.connect(db_path) as conn:
        for fpath in sql_files:
            query = fpath.read_text(encoding="utf-8")
            results[fpath.stem] = pd.read_sql_query(query, conn)
    return results


if __name__ == "__main__":
    db = build_sqlite_warehouse()
    print(f"Built SQLite warehouse: {db}")
    res = run_sql_queries(db)
    for name, df in res.items():
        print(f"\n--- {name} ({len(df)} rows) ---")
        print(df.head(5).to_string(index=False))
