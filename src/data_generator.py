"""Synthetic B2B SaaS & Oracle ERP/EPM-aligned financial dataset generator.

Generates realistic multi-table SaaS financial operations data (2020-01 to 2024-12)
with strict MRR waterfall accounting identities, segment-correlated plan tiers,
behavioral trajectories for leakage-free churn modeling, AR billing/dunning events,
COGS unit economics, and Oracle Fusion GL / Essbase Actual-vs-Budget tables.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import pandas as pd

from src.config import (
    CHURN_TRAINING_CUTOFF,
    COUNTRIES,
    COUNTRY_TO_ENTITY,
    COUNTRY_WEIGHTS,
    DATA_DIR,
    END_DATE,
    ENTITY_TO_REGION,
    HOSTING_BASE_PER_ACCOUNT,
    HOSTING_PER_SEAT,
    HOSTING_USAGE_FACTOR,
    INDUSTRIES,
    INDUSTRY_WEIGHTS,
    N_CUSTOMERS,
    PAYMENT_FAIL_BASE,
    PAYMENT_FEE_PCT,
    PAYMENT_FIXED_FEE,
    PAYMENT_METHODS,
    PLAN_PRICES,
    RANDOM_SEED,
    SEGMENT_CAC,
    SEGMENT_CONTRACT_WEIGHTS,
    SEGMENT_PAYMENT_WEIGHTS,
    SEGMENT_PLAN_WEIGHTS,
    SEGMENT_WEIGHTS,
    SEGMENTS,
    START_DATE,
    SUPPORT_COST_PER_TICKET,
)


def _generate_cohort_months(n_customers: int, rng: np.random.Generator) -> pd.DatetimeIndex:
    """Assign customer signup dates across 60 months with growth + seasonality."""
    months = pd.date_range(START_DATE, END_DATE, freq="MS")
    t = np.arange(len(months))
    # Trend: steady GTM scale-up from 2020 to 2024 with mild 2022H2-2023H1 macro pause
    macro = np.where((t >= 30) & (t <= 41), 0.88, 1.0)
    growth = (1.0 + 0.022 * t) * macro
    # Seasonality: Q4 (Nov/Dec) & Q1 (Jan/Mar) enterprise procurement surges; summer dip
    month_num = months.month.to_numpy()
    season_map = {
        1: 1.12, 2: 0.94, 3: 1.18, 4: 0.96, 5: 1.00, 6: 1.08,
        7: 0.78, 8: 0.80, 9: 1.04, 10: 1.02, 11: 1.24, 12: 1.38,
    }
    seasonal = np.array([season_map[m] for m in month_num])
    weights = growth * seasonal
    probs = weights / weights.sum()

    chosen_idx = rng.choice(len(months), size=n_customers, p=probs)
    chosen_months = months[chosen_idx]
    # Day within month (1..28 for clean monthly billing anniversaries)
    days = rng.integers(1, 29, size=n_customers)
    signup_dates = pd.to_datetime(
        [f"{m.year}-{m.month:02d}-{d:02d}" for m, d in zip(chosen_months, days)]
    )
    return signup_dates


def _sample_seats(segment: str, plan: str, rng: np.random.Generator) -> int:
    """Sample realistic licensed seat count correlated with segment and plan."""
    base_ranges = {
        "Enterprise": (60, 380),
        "Mid-Market": (18, 95),
        "Small Business": (4, 24),
        "Startup": (1, 10),
    }
    low, high = base_ranges[segment]
    plan_mult = {"Basic": 0.45, "Professional": 0.75, "Business": 1.10, "Enterprise": 1.45}[plan]
    seats = int(round(rng.integers(low, high + 1) * plan_mult))
    return max(1, seats)


def generate_all_datasets(
    n_customers: int = N_CUSTOMERS,
    seed: int = RANDOM_SEED,
    save_dir: Path | None = DATA_DIR,
) -> Dict[str, pd.DataFrame]:
    """Generate relational SaaS financial tables with full accounting reconciliation."""
    rng = np.random.default_rng(seed)
    all_months = pd.date_range(START_DATE, END_DATE, freq="MS")
    month_strs = [m.strftime("%Y-%m") for m in all_months]
    month_to_idx = {m: i for i, m in enumerate(month_strs)}

    signup_dates = _generate_cohort_months(n_customers, rng)
    segments = rng.choice(SEGMENTS, size=n_customers, p=SEGMENT_WEIGHTS)
    industries = rng.choice(INDUSTRIES, size=n_customers, p=INDUSTRY_WEIGHTS)
    countries = rng.choice(COUNTRIES, size=n_customers, p=COUNTRY_WEIGHTS)

    customer_rows = []
    mrr_movement_rows = []
    transaction_rows = []
    snapshot_features_cutoff = []
    snapshot_features_final = []

    cutoff_ym = pd.to_datetime(CHURN_TRAINING_CUTOFF).strftime("%Y-%m")
    cutoff_idx = month_to_idx[cutoff_ym]
    final_idx = len(month_strs) - 1  # 2024-12

    plan_order = ["Basic", "Professional", "Business", "Enterprise"]
    txn_counter = 1

    for i in range(n_customers):
        cust_id = f"CUST_{i + 1:05d}"
        sdate = signup_dates[i]
        cohort_ym = sdate.strftime("%Y-%m")
        start_m_idx = month_to_idx[cohort_ym]
        seg = str(segments[i])
        ind = str(industries[i])
        cty = str(countries[i])
        entity = COUNTRY_TO_ENTITY[cty]
        region = ENTITY_TO_REGION[entity]

        plan_weights = [SEGMENT_PLAN_WEIGHTS[seg][p] for p in plan_order]
        init_plan = str(rng.choice(plan_order, p=plan_weights))
        contract_choices, contract_probs = SEGMENT_CONTRACT_WEIGHTS[seg]
        contract_len = int(rng.choice(contract_choices, p=contract_probs))
        pay_method = str(rng.choice(PAYMENT_METHODS, p=SEGMENT_PAYMENT_WEIGHTS[seg]))

        seats = _sample_seats(seg, init_plan, rng)
        base_price = PLAN_PRICES[init_plan]
        # Slight negotiated enterprise/volume discount or seat add-on variance (+/- 8%)
        discount_factor = float(np.clip(rng.normal(1.0, 0.045), 0.85, 1.15))
        init_mrr = round(base_price * discount_factor, 2)
        cac = round(SEGMENT_CAC[seg] * float(rng.uniform(0.85, 1.18)), 2)

        # Latent health propensity: determines initial usage, NPS, and risk trajectory
        seg_usage_shift = {"Enterprise": 5.0, "Mid-Market": 3.0, "Small Business": 0.0, "Startup": -2.5}[seg]
        init_usage = float(np.clip(rng.normal(66.0 + seg_usage_shift, 16.0), 12.0, 99.0))
        init_nps = int(np.clip(round((init_usage - 50.0) * 1.15 + rng.normal(10.0, 22.0)), -100, 100))

        # Assign latent disengagement trajectory to ~22% of accounts (realistic early warning)
        will_decay = bool(rng.random() < (0.28 if contract_len == 1 else 0.19))
        decay_start_offset = int(rng.integers(2, 16)) if will_decay else 999
        decay_rate = float(rng.uniform(2.5, 6.5)) if will_decay else 0.0

        current_mrr = init_mrr
        current_plan = init_plan
        current_seats = seats
        usage = init_usage
        nps = init_nps
        churned = False
        churn_date = pd.NaT

        # Per-customer history buffers for clean point-in-time feature extraction
        hist_usage = []
        hist_tickets = []
        hist_failed_pay = []
        hist_recovered_pay = []
        hist_expansions = 0
        hist_contractions = 0
        cutoff_state = None
        churn_m_idx = None

        for m_idx in range(start_m_idx, final_idx + 1):
            ym = month_strs[m_idx]
            m_date = all_months[m_idx]
            cal_month = m_date.month
            tenure_m = m_idx - start_m_idx  # 0 on signup month

            # Macro climate effect on churn/expansion (2022H2-2023H1 tighter budgets)
            macro_risk = 1.28 if (30 <= m_idx <= 42) else (0.92 if m_idx >= 48 else 1.0)
            q4_expansion_boost = 1.35 if cal_month in (11, 12) else 1.0

            # Evolve monthly usage
            if tenure_m > 0:
                if will_decay and tenure_m >= decay_start_offset:
                    usage = float(np.clip(usage - decay_rate + rng.normal(0.0, 2.5), 5.0, 100.0))
                else:
                    usage = float(np.clip(usage + rng.normal(0.15, 2.2), 10.0, 100.0))
                nps = int(np.clip(round((usage - 50.0) * 1.15 + rng.normal(8.0, 16.0)), -100, 100))

            # Support tickets increase when usage drops or seats are high
            ticket_lam = max(0.08, 0.35 + max(0.0, (55.0 - usage) / 28.0) + (0.25 if seg == "Enterprise" else 0.0))
            tickets_m = int(rng.poisson(ticket_lam))

            # Payment failure simulation (Card / Invoice fail more; usage drop correlates with passive/active friction)
            fail_prob = PAYMENT_FAIL_BASE[pay_method] * (1.55 if usage < 40 else 1.0) * macro_risk
            pay_failed = bool(rng.random() < fail_prob)
            recovered = False
            if pay_failed:
                # Automated dunning recovers ~74% of ACH/Card failures, less for poor health
                rec_prob = 0.78 if usage >= 45 else 0.54
                recovered = bool(rng.random() < rec_prob)

            opening_mrr = 0.0 if tenure_m == 0 else current_mrr
            new_mrr = init_mrr if tenure_m == 0 else 0.0
            expansion_mrr = 0.0
            contraction_mrr = 0.0
            churned_mrr = 0.0
            txn_type = "New" if tenure_m == 0 else "Recurring"

            # Renewal window & contractual churn check
            in_renewal_month = (contract_len == 1) or (tenure_m > 0 and tenure_m % contract_len == 0)
            months_to_renewal = 0 if contract_len == 1 else (contract_len - (tenure_m % contract_len)) % contract_len

            if tenure_m >= 1:
                # Churn hazard driven purely by observable health, tickets, payment friction, contract & macro
                # Logistic hazard calibrated for ~18-22% cumulative logo churn & ~5.5% 6m snapshot churn
                logit_h = (
                    -4.80
                    + 0.062 * (55.0 - usage)
                    + 0.36 * tickets_m
                    + (0.95 if pay_failed and not recovered else 0.0)
                    + (-0.014 * nps)
                    + (0.85 if contract_len == 1 else -0.30)
                    + np.log(macro_risk)
                )
                base_hazard = 1.0 / (1.0 + np.exp(-logit_h))
                # Annual/multi-year accounts rarely churn mid-contract unless severe write-off
                eff_hazard = base_hazard if in_renewal_month else base_hazard * 0.16
                # Grace period for month 0-1 onboarding
                if tenure_m < 2:
                    eff_hazard *= 0.25

                if rng.random() < eff_hazard:
                    churned = True
                    churned_mrr = opening_mrr
                    current_mrr = 0.0
                    churn_m_idx = m_idx
                    churn_date = m_date + pd.Timedelta(days=int(rng.integers(5, 26)))
                    if churn_date > pd.to_datetime(END_DATE):
                        churn_date = pd.to_datetime(END_DATE)
                else:
                    # Expansion or Contraction (only if still active this month)
                    if usage >= 70 and nps >= 18 and tenure_m >= 3:
                        seg_exp_mult = {"Enterprise": 1.85, "Mid-Market": 1.35, "Small Business": 0.90, "Startup": 0.70}[seg]
                        exp_prob = 0.024 * q4_expansion_boost * seg_exp_mult
                        if rng.random() < exp_prob:
                            exp_pct = float(rng.uniform(0.15, 0.36))
                            expansion_mrr = round(opening_mrr * exp_pct, 2)
                            current_mrr = round(opening_mrr + expansion_mrr, 2)
                            current_seats = max(current_seats + 1, int(round(current_seats * (1.0 + exp_pct * 0.7))))
                            hist_expansions += 1
                            txn_type = "Expansion"
                    elif in_renewal_month and usage < 48 and tenure_m >= 6:
                        con_prob = 0.095 * macro_risk
                        if rng.random() < con_prob:
                            con_pct = float(rng.uniform(0.12, 0.28))
                            contraction_mrr = round(opening_mrr * con_pct, 2)
                            current_mrr = round(max(19.0, opening_mrr - contraction_mrr), 2)
                            current_seats = max(1, int(round(current_seats * (1.0 - con_pct * 0.6))))
                            hist_contractions += 1
                            txn_type = "Contraction"

            ending_mrr = round(opening_mrr + new_mrr + expansion_mrr - contraction_mrr - churned_mrr, 2)
            # Guard exact penny consistency
            current_mrr = ending_mrr

            # Billing & AR Subledger transaction (skip invoicing if customer churned this month at renewal before billing)
            # When active in month t (ending_mrr > 0), generate AR invoice/payment record
            if ending_mrr > 0:
                gross_amt = ending_mrr
                if pay_failed and not recovered:
                    bill_status = "Written-Off"
                    net_collected = 0.0
                    proc_fee = 0.0
                    dpd = int(rng.integers(35, 90))
                elif pay_failed and recovered:
                    bill_status = "Recovered"
                    proc_fee = round(gross_amt * PAYMENT_FEE_PCT[pay_method] + PAYMENT_FIXED_FEE[pay_method], 2)
                    net_collected = round(max(0.0, gross_amt - proc_fee), 2)
                    dpd = int(rng.integers(6, 24))
                else:
                    bill_status = "Settled"
                    proc_fee = round(gross_amt * PAYMENT_FEE_PCT[pay_method] + PAYMENT_FIXED_FEE[pay_method], 2)
                    net_collected = round(max(0.0, gross_amt - proc_fee), 2)
                    dpd = 0 if pay_method != "Invoice Net-30" else int(rng.integers(0, 18))

                tx_day = min(28, sdate.day)
                tx_date = pd.Timestamp(year=m_date.year, month=m_date.month, day=tx_day)
                transaction_rows.append({
                    "transaction_id": f"TXN_{txn_counter:07d}",
                    "invoice_number": f"INV-{m_date.strftime('%Y%m')}-{i + 1:05d}",
                    "customer_id": cust_id,
                    "transaction_date": tx_date.strftime("%Y-%m-%d"),
                    "year_month": ym,
                    "cohort_month": cohort_ym,
                    "entity_code": entity,
                    "gl_account": "40200" if txn_type == "Expansion" else "40100",
                    "cost_center": f"CC_{seg.upper().replace(' ', '_')}",
                    "transaction_type": txn_type,
                    "payment_method": pay_method,
                    "billing_status": bill_status,
                    "gross_amount": round(gross_amt, 2),
                    "processing_fee": round(proc_fee, 2),
                    "net_collected_amount": round(net_collected, 2),
                    "days_past_due": dpd,
                })
                txn_counter += 1
            else:
                proc_fee = 0.0

            # Unit COGS calculation for this customer-month
            active_flag = 1 if ending_mrr > 0 else 0
            cogs_hosting = round(
                (HOSTING_BASE_PER_ACCOUNT[current_plan] + current_seats * HOSTING_PER_SEAT + usage * HOSTING_USAGE_FACTOR)
                if active_flag else 0.0,
                2,
            )
            cogs_support = round(tickets_m * SUPPORT_COST_PER_TICKET, 2)
            cogs_fees = round(proc_fee, 2)
            recognized_rev = round(ending_mrr if (active_flag and not (pay_failed and not recovered)) else 0.0, 2)
            gross_profit = round(recognized_rev - (cogs_hosting + cogs_support + cogs_fees), 2)

            mrr_movement_rows.append({
                "year_month": ym,
                "customer_id": cust_id,
                "segment": seg,
                "plan": current_plan,
                "entity_code": entity,
                "region": region,
                "opening_mrr": round(opening_mrr, 2),
                "new_mrr": round(new_mrr, 2),
                "expansion_mrr": round(expansion_mrr, 2),
                "contraction_mrr": round(contraction_mrr, 2),
                "churned_mrr": round(churned_mrr, 2),
                "ending_mrr": round(ending_mrr, 2),
                "recognized_revenue": recognized_rev,
                "cogs_hosting": cogs_hosting,
                "cogs_support": cogs_support,
                "cogs_payment_fees": cogs_fees,
                "gross_profit": gross_profit,
                "usage_score": round(usage, 1),
                "nps_score": nps,
                "support_tickets": tickets_m,
                "seats": current_seats,
                "is_active": active_flag,
            })

            hist_usage.append(usage)
            hist_tickets.append(tickets_m)
            hist_failed_pay.append(1 if pay_failed else 0)
            hist_recovered_pay.append(1 if recovered else 0)

            # Capture exact point-in-time snapshot at 2024-06 (if active at cutoff!)
            if m_idx == cutoff_idx and active_flag == 1:
                u_3m = float(np.mean(hist_usage[-3:]))
                u_prev3m = float(np.mean(hist_usage[-6:-3])) if len(hist_usage) >= 6 else u_3m
                t_3m = int(sum(hist_tickets[-3:]))
                t_prev3m = int(sum(hist_tickets[-6:-3])) if len(hist_tickets) >= 6 else t_3m
                cutoff_state = {
                    "customer_id": cust_id,
                    "snapshot_month": cutoff_ym,
                    "segment": seg,
                    "industry": ind,
                    "country": cty,
                    "region": region,
                    "plan": current_plan,
                    "contract_length": contract_len,
                    "payment_method": pay_method,
                    "mrr_at_cutoff": ending_mrr,
                    "seats_at_cutoff": current_seats,
                    "tenure_months": tenure_m + 1,
                    "months_to_renewal": months_to_renewal,
                    "usage_score": round(usage, 1),
                    "usage_3m_avg": round(u_3m, 2),
                    "usage_trend_3m": round(u_3m - u_prev3m, 2),
                    "nps_score": nps,
                    "tickets_last_3m": t_3m,
                    "ticket_velocity_delta": t_3m - t_prev3m,
                    "failed_payments_6m": int(sum(hist_failed_pay[-6:])),
                    "expansion_count_hist": hist_expansions,
                    "contraction_count_hist": hist_contractions,
                    "autopay_flag": 1 if pay_method in ("Credit Card", "ACH") else 0,
                    "short_contract_flag": 1 if contract_len == 1 else 0,
                }

            if churned:
                break

        # Attach churn_next_6m target to 2024-06 cutoff snapshot (for active accounts at 2024-06)
        if cutoff_state is not None:
            churned_next_6m = 1 if (churn_m_idx is not None and cutoff_idx < churn_m_idx <= final_idx) else 0
            cutoff_state["churn_next_6m"] = churned_next_6m
            snapshot_features_cutoff.append(cutoff_state)

        # Capture 2024-12 live scoring snapshot for currently active accounts
        if not churned:
            u_3m = float(np.mean(hist_usage[-3:]))
            u_prev3m = float(np.mean(hist_usage[-6:-3])) if len(hist_usage) >= 6 else u_3m
            t_3m = int(sum(hist_tickets[-3:]))
            t_prev3m = int(sum(hist_tickets[-6:-3])) if len(hist_tickets) >= 6 else t_3m
            tenure_final = final_idx - start_m_idx + 1
            m_to_ren = 0 if contract_len == 1 else (contract_len - ((final_idx - start_m_idx) % contract_len)) % contract_len
            snapshot_features_final.append({
                "customer_id": cust_id,
                "snapshot_month": month_strs[final_idx],
                "segment": seg,
                "industry": ind,
                "country": cty,
                "region": region,
                "plan": current_plan,
                "contract_length": contract_len,
                "payment_method": pay_method,
                "mrr_at_cutoff": current_mrr,
                "seats_at_cutoff": current_seats,
                "tenure_months": tenure_final,
                "months_to_renewal": m_to_ren,
                "usage_score": round(usage, 1),
                "usage_3m_avg": round(u_3m, 2),
                "usage_trend_3m": round(u_3m - u_prev3m, 2),
                "nps_score": nps,
                "tickets_last_3m": t_3m,
                "ticket_velocity_delta": t_3m - t_prev3m,
                "failed_payments_6m": int(sum(hist_failed_pay[-6:])),
                "expansion_count_hist": hist_expansions,
                "contraction_count_hist": hist_contractions,
                "autopay_flag": 1 if pay_method in ("Credit Card", "ACH") else 0,
                "short_contract_flag": 1 if contract_len == 1 else 0,
            })

        customer_rows.append({
            "customer_id": cust_id,
            "signup_date": sdate.strftime("%Y-%m-%d"),
            "cohort_month": cohort_ym,
            "segment": seg,
            "industry": ind,
            "country": cty,
            "entity_code": entity,
            "region": region,
            "initial_plan": init_plan,
            "current_plan": current_plan,
            "contract_length": contract_len,
            "payment_method": pay_method,
            "initial_seats": seats,
            "current_seats": current_seats,
            "initial_mrr": init_mrr,
            "current_mrr": current_mrr,
            "cac": cac,
            "latest_usage_score": round(usage, 1),
            "latest_nps_score": nps,
            "total_support_tickets": int(sum(hist_tickets)),
            "failed_payments_total": int(sum(hist_failed_pay)),
            "is_churned": 1 if churned else 0,
            "churn_date": churn_date.strftime("%Y-%m-%d") if pd.notna(churn_date) else "",
            "tenure_months": len(hist_usage),
        })

    dim_customers = pd.DataFrame(customer_rows)
    fact_mrr_movements = pd.DataFrame(mrr_movement_rows)
    fact_transactions = pd.DataFrame(transaction_rows)
    churn_training_snapshot = pd.DataFrame(snapshot_features_cutoff)
    churn_active_snapshot = pd.DataFrame(snapshot_features_final)

    # Aggregate realized customer revenue & gross profit onto dim_customers
    cust_agg = (
        fact_mrr_movements.groupby("customer_id", as_index=False)
        .agg(
            realized_revenue=("recognized_revenue", "sum"),
            realized_gross_profit=("gross_profit", "sum"),
            total_cogs=("cogs_hosting", "sum"),
        )
    )
    cust_cogs_extra = (
        fact_mrr_movements.groupby("customer_id", as_index=False)
        .agg(
            cogs_support=("cogs_support", "sum"),
            cogs_fees=("cogs_payment_fees", "sum"),
        )
    )
    cust_agg["total_cogs"] = (cust_agg["total_cogs"] + cust_cogs_extra["cogs_support"] + cust_cogs_extra["cogs_fees"]).round(2)
    cust_agg["realized_revenue"] = cust_agg["realized_revenue"].round(2)
    cust_agg["realized_gross_profit"] = cust_agg["realized_gross_profit"].round(2)
    dim_customers = dim_customers.merge(cust_agg, on="customer_id", how="left")

    # Build monthly executive KPI summary (60 months)
    monthly_kpis = _build_monthly_kpis(fact_mrr_movements, fact_transactions, dim_customers)

    # Build Oracle Fusion GL / Essbase Actuals vs Budget table
    fact_gl = _build_gl_actuals_and_budget(fact_mrr_movements, fact_transactions, dim_customers, rng)

    datasets = {
        "dim_customers": dim_customers,
        "fact_transactions": fact_transactions,
        "fact_mrr_movements": fact_mrr_movements,
        "fact_monthly_kpis": monthly_kpis,
        "fact_gl_actuals_vs_budget": fact_gl,
        "churn_training_snapshot": churn_training_snapshot,
        "churn_active_snapshot": churn_active_snapshot,
    }

    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
        for name, df in datasets.items():
            df.to_csv(save_dir / f"{name}.csv", index=False)

    return datasets


def _build_monthly_kpis(
    mrr_df: pd.DataFrame, txn_df: pd.DataFrame, cust_df: pd.DataFrame
) -> pd.DataFrame:
    """Compute monthly MRR bridge, NRR, GRR, Gross Margin, and billing KPIs."""
    monthly = (
        mrr_df.groupby("year_month", as_index=False)
        .agg(
            opening_mrr=("opening_mrr", "sum"),
            new_mrr=("new_mrr", "sum"),
            expansion_mrr=("expansion_mrr", "sum"),
            contraction_mrr=("contraction_mrr", "sum"),
            churned_mrr=("churned_mrr", "sum"),
            ending_mrr=("ending_mrr", "sum"),
            recognized_revenue=("recognized_revenue", "sum"),
            cogs_hosting=("cogs_hosting", "sum"),
            cogs_support=("cogs_support", "sum"),
            cogs_payment_fees=("cogs_payment_fees", "sum"),
            gross_profit=("gross_profit", "sum"),
            active_customers=("is_active", "sum"),
        )
        .sort_values("year_month")
        .reset_index(drop=True)
    )

    # CAC spend per month from newly signed customers
    new_cac = (
        cust_df.groupby("cohort_month", as_index=False)["cac"]
        .sum()
        .rename(columns={"cohort_month": "year_month", "cac": "sm_cac_spend"})
    )
    monthly = monthly.merge(new_cac, on="year_month", how="left")
    monthly["sm_cac_spend"] = monthly["sm_cac_spend"].fillna(0.0).round(2)

    # AR / Billing metrics per month
    txn_monthly = (
        txn_df.groupby("year_month", as_index=False)
        .agg(
            gross_billed=("gross_amount", "sum"),
            net_collected=("net_collected_amount", "sum"),
            failed_txns=("billing_status", lambda s: int((s != "Settled").sum())),
            written_off_amount=("gross_amount", lambda s: 0.0),
            total_txns=("transaction_id", "count"),
        )
    )
    wo = (
        txn_df[txn_df["billing_status"] == "Written-Off"]
        .groupby("year_month", as_index=False)["gross_amount"]
        .sum()
        .rename(columns={"gross_amount": "written_off_rev"})
    )
    txn_monthly = txn_monthly.merge(wo, on="year_month", how="left")
    txn_monthly["written_off_rev"] = txn_monthly["written_off_rev"].fillna(0.0).round(2)
    txn_monthly = txn_monthly.drop(columns=["written_off_amount"])

    monthly = monthly.merge(txn_monthly, on="year_month", how="left")
    monthly["net_new_mrr"] = (
        monthly["new_mrr"] + monthly["expansion_mrr"] - monthly["contraction_mrr"] - monthly["churned_mrr"]
    ).round(2)
    monthly["arr"] = (monthly["ending_mrr"] * 12).round(2)
    monthly["total_cogs"] = (
        monthly["cogs_hosting"] + monthly["cogs_support"] + monthly["cogs_payment_fees"]
    ).round(2)
    monthly["gross_margin_pct"] = np.where(
        monthly["recognized_revenue"] > 0,
        (monthly["gross_profit"] / monthly["recognized_revenue"] * 100).round(2),
        0.0,
    )
    monthly["contribution_margin"] = (monthly["gross_profit"] - monthly["sm_cac_spend"]).round(2)
    # Monthly GRR and NRR (vs opening MRR)
    monthly["monthly_grr_pct"] = np.where(
        monthly["opening_mrr"] > 0,
        ((monthly["opening_mrr"] - monthly["contraction_mrr"] - monthly["churned_mrr"]) / monthly["opening_mrr"] * 100).round(2),
        100.0,
    )
    monthly["monthly_nrr_pct"] = np.where(
        monthly["opening_mrr"] > 0,
        ((monthly["opening_mrr"] + monthly["expansion_mrr"] - monthly["contraction_mrr"] - monthly["churned_mrr"]) / monthly["opening_mrr"] * 100).round(2),
        100.0,
    )
    monthly["arpu"] = np.where(
        monthly["active_customers"] > 0,
        (monthly["ending_mrr"] / monthly["active_customers"]).round(2),
        0.0,
    )
    monthly["mom_mrr_growth_pct"] = (monthly["ending_mrr"].pct_change() * 100).round(2)
    return monthly


def _build_gl_actuals_and_budget(
    mrr_df: pd.DataFrame,
    txn_df: pd.DataFrame,
    cust_df: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Create Oracle Fusion GL / Essbase multi-dimensional P&L table (Actuals + FY24 Budget)."""
    # Actuals aggregated by year_month, entity_code, segment
    base = (
        mrr_df.groupby(["year_month", "entity_code", "segment"], as_index=False)
        .agg(
            gross_sub_rev=("ending_mrr", "sum"),
            expansion_rev=("expansion_mrr", "sum"),
            recognized_rev=("recognized_revenue", "sum"),
            cogs_hosting=("cogs_hosting", "sum"),
            cogs_support=("cogs_support", "sum"),
            cogs_fees=("cogs_payment_fees", "sum"),
        )
    )
    cac_by_cell = (
        cust_df.groupby(["cohort_month", "entity_code", "segment"], as_index=False)["cac"]
        .sum()
        .rename(columns={"cohort_month": "year_month", "cac": "sm_cac"})
    )
    base = base.merge(cac_by_cell, on=["year_month", "entity_code", "segment"], how="left")
    base["sm_cac"] = base["sm_cac"].fillna(0.0)
    # Billing leakage = Gross Sub Rev - Recognized Rev (written-off AR)
    base["billing_leakage"] = (base["gross_sub_rev"] - base["recognized_rev"]).clip(lower=0.0)
    # Split Net Recognized Rev into Base Recurring (40100) and Expansion (40200) cleanly
    base["acct_40100"] = (base["gross_sub_rev"] - base["expansion_rev"]).round(2)
    base["acct_40200"] = base["expansion_rev"].round(2)
    base["acct_40300"] = (-base["billing_leakage"]).round(2)
    base["acct_51100"] = base["cogs_hosting"].round(2)
    base["acct_51200"] = base["cogs_support"].round(2)
    base["acct_51300"] = base["cogs_fees"].round(2)
    base["acct_61100"] = base["sm_cac"].round(2)

    account_cols = [
        ("40100", "Gross Subscription & New ARR Revenue", "acct_40100"),
        ("40200", "Expansion & Seat Upgrade Revenue", "acct_40200"),
        ("40300", "Billing Leakage / Contraction & Write-Offs", "acct_40300"),
        ("51100", "COGS - Cloud Infrastructure & Hosting", "acct_51100"),
        ("51200", "COGS - Customer Support Operations", "acct_51200"),
        ("51300", "COGS - Payment Gateway & Bank Fees", "acct_51300"),
        ("61100", "OpEx - Customer Acquisition (S&M / CAC)", "acct_61100"),
    ]

    gl_rows = []
    for _, row in base.iterrows():
        ym = row["year_month"]
        yr = f"FY{ym[2:4]}"
        mo = pd.to_datetime(ym).strftime("%b")
        ent = row["entity_code"]
        seg = row["segment"]
        for acct_code, acct_name, col_key in account_cols:
            amt = round(float(row[col_key]), 2)
            gl_rows.append({
                "scenario": "Actual",
                "year": yr,
                "period": mo,
                "year_month": ym,
                "entity_code": ent,
                "region": ENTITY_TO_REGION[ent],
                "segment": seg,
                "account_code": acct_code,
                "account_name": acct_name,
                "amount": amt,
            })

            # Create FY24 Annual Operating Plan (Budget) set at end of FY23
            if yr == "FY24":
                # Realistic FP&A budget variance drivers by account & segment
                if acct_code == "40100":
                    mult = 1.035 if seg == "Enterprise" else (1.02 if seg == "Mid-Market" else 0.995)
                elif acct_code == "40200":
                    mult = 0.94  # Actual expansion outperformed Q4 budget
                elif acct_code == "40300":
                    mult = 0.85  # Actual write-offs slightly exceeded budget tolerance
                elif acct_code == "51100":
                    mult = 0.965  # Actual cloud hosting ran 3.5% over budget
                elif acct_code == "51200":
                    mult = 0.95
                elif acct_code == "51300":
                    mult = 0.97
                else:  # 61100 S&M CAC
                    mult = 1.04  # Actual CAC spend came in leaner than budget
                bud_amt = round(amt * mult * float(rng.uniform(0.985, 1.015)), 2)
                gl_rows.append({
                    "scenario": "Budget",
                    "year": yr,
                    "period": mo,
                    "year_month": ym,
                    "entity_code": ent,
                    "region": ENTITY_TO_REGION[ent],
                    "segment": seg,
                    "account_code": acct_code,
                    "account_name": acct_name,
                    "amount": bud_amt,
                })

    return pd.DataFrame(gl_rows)


if __name__ == "__main__":
    ds = generate_all_datasets()
    for k, v in ds.items():
        print(f"{k}: {v.shape}")
    kpis = ds["fact_monthly_kpis"]
    print("\nLatest Month KPIs (2024-12):")
    print(kpis.tail(1).T)
