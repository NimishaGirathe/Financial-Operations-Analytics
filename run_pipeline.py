"""End-to-end orchestrator for Financial Operations Analytics & Oracle EPM pipeline."""

from __future__ import annotations

from src.churn_modeling import run_churn_pipeline
from src.data_generator import generate_all_datasets
from src.financial_analysis import run_financial_analysis
from src.forecasting import run_forecasting_pipeline
from src.oracle_epm_bridge import build_smartview_workbook, export_essbase_metadata
from src.reporting import build_executive_pdf_report, build_interactive_html_dashboard
from src.sql_warehouse import build_sqlite_warehouse, run_sql_queries
from src.visualizations import generate_all_visuals


def main() -> None:
    print("1/6 Generating synthetic SaaS & Oracle ERP/EPM dataset...")
    datasets = generate_all_datasets()

    print("2/6 Building SQLite warehouse & executing SQL analytical queries...")
    db_path = build_sqlite_warehouse(datasets)
    sql_results = run_sql_queries(db_path)
    print(f"    Executed {len(sql_results)} SQL scripts cleanly.")

    print("3/6 Running cohort, unit economics, variance & clustering analytics...")
    fin_results = run_financial_analysis(save_outputs=True)

    print("4/6 Running time-series forecasting & FY25 FP&A scenario modeling...")
    fc_results = run_forecasting_pipeline(save_outputs=True)

    print("5/6 Running leakage-free churn modeling & CS ROI scoring...")
    churn_results = run_churn_pipeline(save_outputs=True)

    print("6/6 Exporting Oracle Essbase/Smart View workbook, visuals, HTML & PDF...")
    export_essbase_metadata()
    xlsx_path = build_smartview_workbook()
    viz_paths = generate_all_visuals(fin_results, fc_results, churn_results)
    html_path = build_interactive_html_dashboard(fin_results, fc_results, churn_results)
    pdf_path = build_executive_pdf_report(fin_results, fc_results, churn_results)

    print("\nPipeline complete!")
    print(f"  - Oracle EPM Excel: {xlsx_path}")
    print(f"  - Interactive HTML: {html_path}")
    print(f"  - Executive PDF:    {pdf_path}")
    print(f"  - PNG Charts ({len(viz_paths)}): {viz_paths[0].parent}")


if __name__ == "__main__":
    main()
