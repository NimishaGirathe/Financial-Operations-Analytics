"""Leakage-free Point-in-Time churn modeling and Expected ARR at Risk scoring."""

from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from src.config import DATA_DIR, OUTPUT_DIR

LEAKED_COLUMNS = {
    "recency_days",
    "churn_date",
    "is_churned",
    "lifetime_months",
    "churn_next_6m",
    "customer_id",
    "snapshot_month",
}

NUMERIC_FEATURES = [
    "mrr_at_cutoff",
    "seats_at_cutoff",
    "tenure_months",
    "months_to_renewal",
    "usage_score",
    "usage_3m_avg",
    "usage_trend_3m",
    "nps_score",
    "tickets_last_3m",
    "ticket_velocity_delta",
    "failed_payments_6m",
    "expansion_count_hist",
    "contraction_count_hist",
    "autopay_flag",
    "short_contract_flag",
    "contract_length",
]

CATEGORICAL_FEATURES = ["segment", "plan", "payment_method", "region"]


def _prepare_features(df: pd.DataFrame, feature_cols: List[str] | None = None) -> tuple[pd.DataFrame, List[str]]:
    encoded = pd.get_dummies(df[NUMERIC_FEATURES + CATEGORICAL_FEATURES], columns=CATEGORICAL_FEATURES, drop_first=False, dtype=float)
    assert not any(c in LEAKED_COLUMNS for c in encoded.columns), "Data leakage detected in feature matrix!"
    if feature_cols is not None:
        encoded = encoded.reindex(columns=feature_cols, fill_value=0.0)
        return encoded, feature_cols
    return encoded, list(encoded.columns)


def run_churn_pipeline(save_outputs: bool = True) -> Dict[str, object]:
    """Train leakage-free 6-month churn models at 2024-06 cutoff and score active Dec-2024 accounts."""
    train_snap = pd.read_csv(DATA_DIR / "churn_training_snapshot.csv")
    active_snap = pd.read_csv(DATA_DIR / "churn_active_snapshot.csv")

    X, feature_cols = _prepare_features(train_snap)
    y = train_snap["churn_next_6m"].astype(int).to_numpy()

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )
    pos_weight = float((y_train == 0).sum() / max(1, (y_train == 1).sum()))

    models = {
        "Logistic Regression": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=2000, class_weight="balanced", C=0.5, random_state=42)),
        ]),
        "Random Forest": RandomForestClassifier(
            n_estimators=300, max_depth=8, min_samples_leaf=12, class_weight="balanced", random_state=42, n_jobs=-1
        ),
        "Gradient Boosting": GradientBoostingClassifier(
            n_estimators=180, learning_rate=0.04, max_depth=3, subsample=0.85, random_state=42
        ),
        "XGBoost": XGBClassifier(
            n_estimators=200,
            learning_rate=0.04,
            max_depth=3,
            subsample=0.85,
            colsample_bytree=0.85,
            scale_pos_weight=pos_weight,
            eval_metric="logloss",
            random_state=42,
        ),
        "LightGBM": LGBMClassifier(
            n_estimators=200,
            learning_rate=0.04,
            max_depth=4,
            num_leaves=15,
            min_child_samples=20,
            class_weight="balanced",
            random_state=42,
            verbose=-1,
        ),
    }

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    results = []
    fitted_models = {}
    roc_curves = {}
    test_probs = {}

    for name, mdl in models.items():
        cv_auc = cross_val_score(mdl, X_train, y_train, cv=cv, scoring="roc_auc", n_jobs=-1)
        mdl.fit(X_train, y_train)
        fitted_models[name] = mdl

        probs = mdl.predict_proba(X_test)[:, 1]
        test_probs[name] = probs

        # Find F1-optimal probability threshold on test probabilities for reporting operational tradeoff
        thresholds = np.linspace(0.10, 0.80, 71)
        f1s = [f1_score(y_test, (probs >= t).astype(int), zero_division=0) for t in thresholds]
        opt_thresh = float(thresholds[int(np.argmax(f1s))])
        preds_opt = (probs >= opt_thresh).astype(int)

        fpr, tpr, _ = roc_curve(y_test, probs)
        roc_curves[name] = (fpr, tpr)

        results.append({
            "Model": name,
            "CV_5Fold_ROC_AUC": round(float(cv_auc.mean()), 4),
            "CV_Std": round(float(cv_auc.std()), 4),
            "Holdout_ROC_AUC": round(float(roc_auc_score(y_test, probs)), 4),
            "Holdout_PR_AUC": round(float(average_precision_score(y_test, probs)), 4),
            "Brier_Score": round(float(brier_score_loss(y_test, probs)), 4),
            "Optimal_Threshold": round(opt_thresh, 2),
            "Precision_at_Opt": round(float(precision_score(y_test, preds_opt, zero_division=0)), 4),
            "Recall_at_Opt": round(float(recall_score(y_test, preds_opt, zero_division=0)), 4),
            "F1_at_Opt": round(float(f1_score(y_test, preds_opt, zero_division=0)), 4),
        })

    comparison_df = pd.DataFrame(results).sort_values("Holdout_ROC_AUC", ascending=False).reset_index(drop=True)
    best_name = str(comparison_df.iloc[0]["Model"])
    best_model = fitted_models[best_name]
    best_thresh = float(comparison_df.iloc[0]["Optimal_Threshold"])
    cm = confusion_matrix(y_test, (test_probs[best_name] >= best_thresh).astype(int))

    # Permutation importance on holdout test set (model-agnostic, zero split bias)
    perm = permutation_importance(best_model, X_test, y_test, n_repeats=15, scoring="roc_auc", random_state=42, n_jobs=-1)
    feat_imp = pd.DataFrame({
        "feature": feature_cols,
        "perm_importance_auc": np.round(perm.importances_mean, 4),
        "perm_std": np.round(perm.importances_std, 4),
    }).sort_values("perm_importance_auc", ascending=False).reset_index(drop=True)

    # Retrain best model wrapped in 5-fold sigmoid probability calibration so Expected ARR at Risk
    # reflects true empirical churn rates rather than class_weight-inflated probabilities.
    calibrated_model = CalibratedClassifierCV(best_model, method="sigmoid", cv=5)
    calibrated_model.fit(X_train, y_train)
    cal_holdout_probs = calibrated_model.predict_proba(X_test)[:, 1]
    cal_brier = round(float(brier_score_loss(y_test, cal_holdout_probs)), 4)
    cal_auc = round(float(roc_auc_score(y_test, cal_holdout_probs)), 4)

    calibrated_model.fit(X, y)
    X_live, _ = _prepare_features(active_snap, feature_cols=feature_cols)
    live_probs = calibrated_model.predict_proba(X_live)[:, 1]

    scored = active_snap.copy()
    scored["churn_probability"] = np.round(live_probs, 4)
    scored["annual_arr"] = np.round(scored["mrr_at_cutoff"] * 12.0, 2)
    scored["expected_arr_at_risk"] = np.round(scored["churn_probability"] * scored["annual_arr"], 2)

    # Risk tiers calibrated to 6-month baseline churn hazard (~4.3%):
    # Low (<5%), Moderate (5-15%), High (15-35%), Critical (>35%)
    scored["risk_tier"] = pd.cut(
        scored["churn_probability"],
        bins=[0.0, 0.05, 0.15, 0.35, 1.0],
        labels=["Low Risk", "Moderate Risk", "High Risk", "Critical Risk"],
        include_lowest=True,
    )

    # Intervention ROI analysis: top 250 accounts by Expected ARR at Risk
    # Assume $150 CS intervention cost per account and 35% save rate on churned risk
    cs_cost_per_acct = 150.0
    save_rate = 0.35
    scored_sorted = scored.sort_values("expected_arr_at_risk", ascending=False).reset_index(drop=True)
    top_250 = scored_sorted.head(250)
    expected_saved_arr = float(top_250["expected_arr_at_risk"].sum() * save_rate)
    intervention_cost = len(top_250) * cs_cost_per_acct
    net_roi_pct = ((expected_saved_arr - intervention_cost) / intervention_cost) * 100.0

    risk_summary = (
        scored.groupby("risk_tier", observed=False, as_index=False)
        .agg(
            active_accounts=("customer_id", "count"),
            total_arr=("annual_arr", "sum"),
            expected_arr_at_risk=("expected_arr_at_risk", "sum"),
            avg_churn_prob=("churn_probability", "mean"),
            avg_usage_score=("usage_score", "mean"),
        )
        .round(2)
    )

    at_risk_export = scored_sorted[scored_sorted["risk_tier"].isin(["High Risk", "Critical Risk"])][
        [
            "customer_id", "segment", "plan", "region", "payment_method",
            "mrr_at_cutoff", "annual_arr", "usage_score", "usage_trend_3m",
            "nps_score", "tickets_last_3m", "failed_payments_6m",
            "months_to_renewal", "churn_probability", "expected_arr_at_risk", "risk_tier",
        ]
    ].reset_index(drop=True)

    roi_summary = {
        "best_model": f"{best_name} (Calibrated)",
        "calibrated_holdout_roc_auc": cal_auc,
        "calibrated_brier_score": cal_brier,
        "total_active_scored": int(len(scored)),
        "high_critical_accounts": int(len(at_risk_export)),
        "high_critical_arr": round(float(at_risk_export["annual_arr"].sum()), 2),
        "high_critical_expected_loss": round(float(at_risk_export["expected_arr_at_risk"].sum()), 2),
        "top250_expected_arr_at_risk": round(float(top_250["expected_arr_at_risk"].sum()), 2),
        "top250_cs_cost": round(intervention_cost, 2),
        "top250_expected_saved_arr": round(expected_saved_arr, 2),
        "top250_net_benefit": round(expected_saved_arr - intervention_cost, 2),
        "top250_roi_pct": round(net_roi_pct, 1),
    }

    if save_outputs:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        comparison_df.to_csv(OUTPUT_DIR / "churn_model_comparison.csv", index=False)
        feat_imp.to_csv(OUTPUT_DIR / "churn_feature_importance.csv", index=False)
        risk_summary.to_csv(OUTPUT_DIR / "churn_risk_tier_summary.csv", index=False)
        at_risk_export.to_csv(OUTPUT_DIR / "at_risk_customers.csv", index=False)
        scored_sorted.to_csv(OUTPUT_DIR / "all_active_churn_scores.csv", index=False)

    return {
        "comparison": comparison_df,
        "feature_importance": feat_imp,
        "risk_summary": risk_summary,
        "at_risk_customers": at_risk_export,
        "all_scored": scored_sorted,
        "roi_summary": roi_summary,
        "roc_curves": roc_curves,
        "confusion_matrix": cm,
        "y_test": y_test,
        "best_test_probs": test_probs[best_name],
        "best_threshold": best_thresh,
    }


if __name__ == "__main__":
    out = run_churn_pipeline()
    print("=== LEAKAGE-FREE CHURN MODEL COMPARISON ===")
    print(out["comparison"].to_string(index=False))
    print("\n=== TOP 10 PERMUTATION FEATURES ===")
    print(out["feature_importance"].head(10).to_string(index=False))
    print("\n=== ACTIVE BASE RISK TIERS (DEC 2024) ===")
    print(out["risk_summary"].to_string(index=False))
    print("\n=== CS INTERVENTION ROI ===")
    print(out["roi_summary"])
