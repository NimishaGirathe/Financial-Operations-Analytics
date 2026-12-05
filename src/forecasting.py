"""Revenue time-series diagnostics, multi-model rolling CV, and FY25 FP&A scenario modeling."""

from __future__ import annotations

import warnings
from typing import Dict

import numpy as np
import pandas as pd
from prophet import Prophet
from sklearn.metrics import mean_absolute_error, mean_squared_error
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.seasonal import seasonal_decompose
from statsmodels.tsa.statespace.sarimax import SARIMAX
from statsmodels.tsa.stattools import adfuller, kpss

from src.config import DATA_DIR, OUTPUT_DIR

warnings.filterwarnings("ignore")


def _calc_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    mape = float(np.mean(np.abs((y_true - y_pred) / np.maximum(y_true, 1.0))) * 100.0)
    wape = float(np.sum(np.abs(y_true - y_pred)) / np.sum(np.abs(y_true)) * 100.0)
    return {"MAE": round(mae, 2), "RMSE": round(rmse, 2), "MAPE_pct": round(mape, 2), "WAPE_pct": round(wape, 2)}


def _fit_best_sarimax(train_series: pd.Series) -> tuple[tuple[int, int, int], tuple[int, int, int, int], object]:
    best_aic = np.inf
    best_order = (1, 1, 1)
    best_seasonal = (0, 0, 0, 12)
    best_fit = None
    candidates = [
        ((1, 1, 1), (0, 0, 0, 12)),
        ((1, 1, 2), (0, 0, 0, 12)),
        ((2, 1, 1), (0, 0, 0, 12)),
        ((1, 1, 1), (1, 0, 0, 12)),
        ((1, 1, 1), (0, 1, 1, 12)),
        ((0, 1, 1), (0, 1, 1, 12)),
        ((1, 1, 0), (1, 0, 0, 12)),
    ]
    for order, seas in candidates:
        try:
            mod = SARIMAX(
                train_series,
                order=order,
                seasonal_order=seas,
                trend="t" if (order[1] == 0 and seas[1] == 0) else "n",
                enforce_stationarity=False,
                enforce_invertibility=False,
            )
            fit = mod.fit(disp=False)
            if np.isfinite(fit.aic) and fit.aic < best_aic:
                best_aic = float(fit.aic)
                best_order = order
                best_seasonal = seas
                best_fit = fit
        except Exception:
            continue
    return best_order, best_seasonal, best_fit


def _fit_holt_winters(train_series: pd.Series, steps: int) -> np.ndarray:
    try:
        hw = ExponentialSmoothing(
            train_series,
            trend="add",
            damped_trend=False,
            seasonal="add",
            seasonal_periods=12,
        ).fit(optimized=True)
    except Exception:
        hw = ExponentialSmoothing(train_series, trend="add").fit(optimized=True)
    return hw.forecast(steps).to_numpy()


def _fit_prophet(train_series: pd.Series, steps: int) -> pd.DataFrame:
    df_p = pd.DataFrame({"ds": train_series.index, "y": train_series.values})
    m = Prophet(
        yearly_seasonality=True,
        weekly_seasonality=False,
        daily_seasonality=False,
        seasonality_mode="multiplicative",
        changepoint_prior_scale=0.08,
    )
    m.fit(df_p)
    future = m.make_future_dataframe(periods=steps, freq="MS")
    fc = m.predict(future).tail(steps)
    return fc[["ds", "yhat", "yhat_lower", "yhat_upper"]].reset_index(drop=True)


def _driver_based_forecast(kpis_df: pd.DataFrame, cutoff_idx: int, steps: int) -> np.ndarray:
    """Bottom-up SaaS driver forecast: Opening MRR * NRR + seasonal New Logo MRR."""
    hist = kpis_df.iloc[:cutoff_idx].copy()
    hist["cal_month"] = pd.to_datetime(hist["year_month"] + "-01").dt.month
    recent_12 = hist.tail(12)
    avg_nrr_factor = float((recent_12["monthly_nrr_pct"] / 100.0).mean())
    base_new_mrr = float(recent_12["new_mrr"].mean())
    # Seasonal multiplier from last 24 months of new_mrr
    hist_24 = hist.tail(24)
    month_idx = hist_24.groupby("cal_month")["new_mrr"].mean() / hist_24["new_mrr"].mean()
    # Collection ratio (recognized_revenue / ending_mrr)
    coll_ratio = float((recent_12["recognized_revenue"] / recent_12["ending_mrr"]).mean())

    curr_mrr = float(hist.iloc[-1]["ending_mrr"])
    last_date = pd.to_datetime(hist.iloc[-1]["year_month"] + "-01")
    preds = []
    for s in range(1, steps + 1):
        fdate = last_date + pd.DateOffset(months=s)
        seas_mult = float(month_idx.get(fdate.month, 1.0))
        # Slight organic GTM growth of 0.8%/mo on new logo pipeline
        new_mrr_proj = base_new_mrr * seas_mult * (1.008 ** s)
        curr_mrr = curr_mrr * avg_nrr_factor + new_mrr_proj
        preds.append(round(curr_mrr * coll_ratio, 2))
    return np.array(preds)


def run_forecasting_pipeline(save_outputs: bool = True) -> Dict[str, object]:
    """Run full time-series diagnostics, holdout/rolling CV, and FY25 3-scenario FP&A."""
    kpis = pd.read_csv(DATA_DIR / "fact_monthly_kpis.csv").sort_values("year_month").reset_index(drop=True)
    ts_idx = pd.to_datetime(kpis["year_month"] + "-01")
    ts_rev = pd.Series(kpis["recognized_revenue"].to_numpy(), index=ts_idx, name="recognized_revenue")
    ts_rev.index.freq = "MS"

    # 1. Decomposition & Stationarity
    decomp = seasonal_decompose(ts_rev, model="additive", period=12)
    seas_strength = float(max(0.0, 1.0 - decomp.resid.var() / (decomp.seasonal + decomp.resid).var()))
    trend_strength = float(max(0.0, 1.0 - decomp.resid.var() / (decomp.trend + decomp.resid).var()))

    adf_raw = adfuller(ts_rev)
    adf_diff = adfuller(ts_rev.diff().dropna())
    adf_seas_diff = adfuller(ts_rev.diff(12).diff(1).dropna())
    kpss_raw = kpss(ts_rev, regression="ct", nlags="auto")

    diagnostics = {
        "seasonal_strength": round(seas_strength, 3),
        "trend_strength": round(trend_strength, 3),
        "adf_raw_stat": round(float(adf_raw[0]), 4),
        "adf_raw_p": round(float(adf_raw[1]), 4),
        "adf_diff1_stat": round(float(adf_diff[0]), 4),
        "adf_diff1_p": round(float(adf_diff[1]), 4),
        "adf_seas_diff_stat": round(float(adf_seas_diff[0]), 4),
        "adf_seas_diff_p": round(float(adf_seas_diff[1]), 4),
        "kpss_raw_p": round(float(kpss_raw[1]), 4),
    }

    # 2. FY2024 Holdout Benchmark (first 48 months train -> last 12 months test)
    train_rev = ts_rev.iloc[:48]
    test_rev = ts_rev.iloc[48:]

    sar_order, sar_seas, sar_fit = _fit_best_sarimax(train_rev)
    sar_pred = sar_fit.forecast(steps=12).to_numpy()
    hw_pred = _fit_holt_winters(train_rev, steps=12)
    pr_df = _fit_prophet(train_rev, steps=12)
    pr_pred = pr_df["yhat"].to_numpy()
    drv_pred = _driver_based_forecast(kpis, cutoff_idx=48, steps=12)

    # Ljung-Box residual check on SARIMAX
    lb_p = float(acorr_ljungbox(sar_fit.resid.dropna(), lags=[12], return_df=True)["lb_pvalue"].iloc[0])
    diagnostics["sarimax_order"] = f"{sar_order}x{sar_seas}"
    diagnostics["sarimax_ljungbox_p"] = round(lb_p, 4)

    # Rolling-origin 3-fold CV (horizons 6m at cutoffs 36, 42, 48)
    rolling_errors = {k: [] for k in ["SARIMAX", "Holt-Winters", "Prophet", "Driver-Based SaaS"]}
    for cut in (36, 42, 48):
        tr = ts_rev.iloc[:cut]
        te = ts_rev.iloc[cut : cut + 6].to_numpy()
        _, _, f_sar = _fit_best_sarimax(tr)
        rolling_errors["SARIMAX"].append(_calc_metrics(te, f_sar.forecast(steps=6).to_numpy())["MAPE_pct"])
        rolling_errors["Holt-Winters"].append(_calc_metrics(te, _fit_holt_winters(tr, 6))["MAPE_pct"])
        rolling_errors["Prophet"].append(_calc_metrics(te, _fit_prophet(tr, 6)["yhat"].to_numpy())["MAPE_pct"])
        rolling_errors["Driver-Based SaaS"].append(_calc_metrics(te, _driver_based_forecast(kpis, cut, 6))["MAPE_pct"])

    holdout_preds = {
        "SARIMAX": sar_pred,
        "Holt-Winters": hw_pred,
        "Prophet": pr_pred,
        "Driver-Based SaaS": drv_pred,
    }
    bench_rows = []
    for mname, preds in holdout_preds.items():
        met = _calc_metrics(test_rev.to_numpy(), preds)
        met["Model"] = mname
        met["Rolling_CV_6m_MAPE_pct"] = round(float(np.mean(rolling_errors[mname])), 2)
        bench_rows.append(met)
    benchmark_df = pd.DataFrame(bench_rows)[["Model", "MAE", "RMSE", "MAPE_pct", "WAPE_pct", "Rolling_CV_6m_MAPE_pct"]]
    benchmark_df = benchmark_df.sort_values("MAPE_pct").reset_index(drop=True)

    # 3. Full-history FY2025 12-Month Forecasts (all 4 models)
    f_order, f_seas, full_sar = _fit_best_sarimax(ts_rev)
    sar_fc_obj = full_sar.get_forecast(steps=12)
    sar_fy25 = sar_fc_obj.predicted_mean.to_numpy()
    sar_ci = sar_fc_obj.conf_int().to_numpy()
    hw_fy25 = _fit_holt_winters(ts_rev, steps=12)
    pr_fy25_df = _fit_prophet(ts_rev, steps=12)
    pr_fy25 = pr_fy25_df["yhat"].to_numpy()
    drv_fy25 = _driver_based_forecast(kpis, cutoff_idx=60, steps=12)

    fy25_dates = pd.date_range("2025-01-01", periods=12, freq="MS")
    fy25_models = pd.DataFrame({
        "year_month": fy25_dates.strftime("%Y-%m"),
        "SARIMAX": np.round(sar_fy25, 2),
        "SARIMAX_Lower95": np.round(sar_ci[:, 0], 2),
        "SARIMAX_Upper95": np.round(sar_ci[:, 1], 2),
        "Holt_Winters": np.round(hw_fy25, 2),
        "Prophet": np.round(pr_fy25, 2),
        "Driver_Based_SaaS": np.round(drv_fy25, 2),
    })

    # 4. FP&A 3-Scenario Model (Base / Upside / Downside) anchored to Driver-Based + Prophet blend
    fy24_kpis = kpis.tail(12).copy()
    fy24_kpis["cal_month"] = pd.to_datetime(fy24_kpis["year_month"] + "-01").dt.month
    seas_new_map = (fy24_kpis.set_index("cal_month")["new_mrr"] / fy24_kpis["new_mrr"].mean()).to_dict()
    base_new_mrr = float(fy24_kpis["new_mrr"].mean())
    base_nrr = float((fy24_kpis["monthly_nrr_pct"] / 100.0).mean())
    base_gm = float(fy24_kpis["gross_margin_pct"].mean() / 100.0)
    coll_ratio = float((fy24_kpis["recognized_revenue"] / fy24_kpis["ending_mrr"]).mean())
    avg_cac_to_new_mrr = float(fy24_kpis["sm_cac_spend"].sum() / fy24_kpis["new_mrr"].sum())

    scenario_specs = {
        "Forecast_Base": {
            "nrr_delta_mo": 0.0000,
            "new_mrr_mult": 1.04,
            "gm_target": base_gm,
            "collection_ratio": coll_ratio,
        },
        "Forecast_Upside": {
            "nrr_delta_mo": 0.0018,  # ~+2.2% annualized NRR via CS retention + expansion
            "new_mrr_mult": 1.15,
            "gm_target": min(0.86, base_gm + 0.012),  # +120 bps from ACH migration & infra tuning
            "collection_ratio": min(0.997, coll_ratio + 0.003),
        },
        "Forecast_Downside": {
            "nrr_delta_mo": -0.0022,  # ~-2.6% annualized NRR under macro pressure
            "new_mrr_mult": 0.88,
            "gm_target": base_gm - 0.015,
            "collection_ratio": coll_ratio - 0.004,
        },
    }

    scen_rows = []
    start_mrr = float(kpis.iloc[-1]["ending_mrr"])
    for scen_name, spec in scenario_specs.items():
        curr_mrr = start_mrr
        for s_idx, fdate in enumerate(fy25_dates, start=1):
            open_m = curr_mrr
            new_m = base_new_mrr * spec["new_mrr_mult"] * seas_new_map.get(fdate.month, 1.0) * (1.006 ** s_idx)
            nrr_m = base_nrr + spec["nrr_delta_mo"]
            retained_plus_exp = open_m * nrr_m
            end_m = retained_plus_exp + new_m
            rec_rev = end_m * spec["collection_ratio"]
            gp = rec_rev * spec["gm_target"]
            cogs = rec_rev - gp
            cac_spend = new_m * avg_cac_to_new_mrr * (0.95 if scen_name == "Forecast_Upside" else 1.0)
            contrib = gp - cac_spend
            scen_rows.append({
                "scenario": scen_name,
                "year": "FY25",
                "period": fdate.strftime("%b"),
                "year_month": fdate.strftime("%Y-%m"),
                "opening_mrr": round(open_m, 2),
                "new_mrr": round(new_m, 2),
                "net_retention_mrr_delta": round(retained_plus_exp - open_m, 2),
                "ending_mrr": round(end_m, 2),
                "arr": round(end_m * 12.0, 2),
                "recognized_revenue": round(rec_rev, 2),
                "total_cogs": round(cogs, 2),
                "gross_profit": round(gp, 2),
                "gross_margin_pct": round(spec["gm_target"] * 100.0, 2),
                "sm_cac_spend": round(cac_spend, 2),
                "contribution_margin": round(contrib, 2),
            })
            curr_mrr = end_m

    fy25_scenarios = pd.DataFrame(scen_rows)

    holdout_df = pd.DataFrame({
        "year_month": test_rev.index.strftime("%Y-%m"),
        "Actual": np.round(test_rev.to_numpy(), 2),
        "SARIMAX": np.round(sar_pred, 2),
        "Holt_Winters": np.round(hw_pred, 2),
        "Prophet": np.round(pr_pred, 2),
        "Driver_Based_SaaS": np.round(drv_pred, 2),
    })

    if save_outputs:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        benchmark_df.to_csv(OUTPUT_DIR / "forecast_benchmark_metrics.csv", index=False)
        holdout_df.to_csv(OUTPUT_DIR / "forecast_holdout_2024.csv", index=False)
        fy25_models.to_csv(OUTPUT_DIR / "forecast_fy25_models.csv", index=False)
        fy25_scenarios.to_csv(OUTPUT_DIR / "forecast_fy25_scenarios.csv", index=False)

    return {
        "diagnostics": diagnostics,
        "decomposition": decomp,
        "ts_rev": ts_rev,
        "benchmark": benchmark_df,
        "holdout": holdout_df,
        "fy25_models": fy25_models,
        "fy25_scenarios": fy25_scenarios,
    }


if __name__ == "__main__":
    out = run_forecasting_pipeline()
    print("=== TIME SERIES DIAGNOSTICS ===")
    print(out["diagnostics"])
    print("\n=== MODEL BENCHMARK (2024 HOLDOUT + 3-FOLD ROLLING CV) ===")
    print(out["benchmark"].to_string(index=False))
    print("\n=== FY25 SCENARIO SUMMARY ===")
    scen_sum = (
        out["fy25_scenarios"]
        .groupby("scenario", as_index=False)
        .agg(
            fy25_revenue=("recognized_revenue", "sum"),
            fy25_gross_profit=("gross_profit", "sum"),
            fy25_contribution=("contribution_margin", "sum"),
            dec25_ending_arr=("arr", "last"),
        )
        .round(2)
    )
    print(scen_sum.to_string(index=False))
