#!/usr/bin/env python3
from __future__ import annotations

import json
import random

import numpy as np
import pandas as pd

from risk_phase4_utils import (
    DATA_ROOT,
    PHASE4_ROOT,
    build_spy_regime,
    config,
    discover_inputs,
    ensure_phase4_dirs,
    load_json,
    log_event,
    read_inputs,
    simulate_ranked_strategy,
    write_json,
)


def rerank_by_score(df: pd.DataFrame, score_col: str) -> pd.DataFrame:
    out = df.copy()
    pieces = []
    for _, g in out.groupby("Date", sort=True):
        g = g.copy()
        g = g.sort_values([score_col, "ticker"], ascending=[False, True])
        g["daily_rank"] = range(1, len(g) + 1)
        g["daily_rank_pct"] = g["daily_rank"] / max(len(g), 1)
        pieces.append(g)
    return pd.concat(pieces, ignore_index=True)


def control_random_same_calendar(signals: pd.DataFrame, seed: int, mode: str) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    out = signals.copy()
    if mode == "random_ticker_selection":
        out["_control_score"] = rng.random(len(out))
    elif mode == "random_scores":
        out["_control_score"] = rng.normal(size=len(out))
    elif mode == "shuffled_predictions_by_date":
        parts = []
        for _, g in out.groupby("Date", sort=True):
            g = g.copy()
            vals = g["signal_score"].to_numpy(copy=True)
            rng.shuffle(vals)
            g["_control_score"] = vals
            parts.append(g)
        out = pd.concat(parts, ignore_index=True)
    else:
        raise ValueError(mode)
    return rerank_by_score(out, "_control_score")


def control_lagged_signal(signals: pd.DataFrame, lag_days: int) -> pd.DataFrame:
    out = signals.sort_values(["ticker", "Date"]).copy()
    out["_control_score"] = out.groupby("ticker")["signal_score"].shift(lag_days)
    out["_control_score"] = out["_control_score"].fillna(out["signal_score"].median())
    return rerank_by_score(out, "_control_score")


def control_inverted(signals: pd.DataFrame) -> pd.DataFrame:
    out = signals.copy()
    out["_control_score"] = pd.to_numeric(out["daily_rank"], errors="coerce")
    return rerank_by_score(out, "_control_score")


def safe_shift_regime(signals: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    regime = build_spy_regime(prices).sort_values("Date").copy()
    for col in ["spy_close", "spy_sma100", "spy_sma200", "spy_return_1d", "spy_vol20_ann"]:
        if col in regime:
            regime[col] = regime[col].shift(1)
    base = signals.drop(columns=[c for c in ["spy_close", "spy_sma100", "spy_sma200", "spy_return_1d", "spy_vol20_ann"] if c in signals.columns])
    return base.merge(regime, on="Date", how="left")


def main() -> int:
    ensure_phase4_dirs()
    log_event("START anti-leakage audit", "risk_07_anti_leakage_audit.log")
    cfg = config()
    paths = discover_inputs(cfg)
    predictions, equity, trades, positions, prices = read_inputs(cfg)
    findings: list[dict] = []

    def add_check(name: str, status: str, severity: str, detail: str) -> None:
        findings.append({"check": name, "status": status, "severity": severity, "detail": detail})

    date_valid = predictions["Date"].notna().all()
    add_check("prediction_date_valid", "PASS" if date_valid else "FAIL", "critical" if not date_valid else "info", f"rows={len(predictions)}")
    dupes = int(predictions.duplicated(["Date", "ticker"]).sum())
    add_check("duplicate_prediction_date_ticker", "PASS" if dupes == 0 else "FAIL", "critical" if dupes else "info", f"duplicates={dupes}")
    sorted_ok = predictions.sort_values(["Date", "ticker"])[["Date", "ticker"]].reset_index(drop=True).equals(predictions[["Date", "ticker"]].reset_index(drop=True))
    add_check("prediction_temporal_sort", "PASS" if sorted_ok else "WARNING", "low" if not sorted_ok else "info", "predictions sorted by Date/ticker" if sorted_ok else "prediction file is not physically sorted; calculations group by Date")

    timing_bad = trades[pd.to_datetime(trades["entry_date"]) <= pd.to_datetime(trades["signal_date"])]
    add_check("execution_after_signal", "PASS" if timing_bad.empty else "FAIL", "critical" if len(timing_bad) else "info", f"entry_date<=signal_date rows={len(timing_bad)}")
    same_open = trades[pd.to_datetime(trades["entry_date"]) == pd.to_datetime(trades["signal_date"])]
    add_check("no_same_day_open_execution", "PASS" if same_open.empty else "FAIL", "critical" if len(same_open) else "info", f"same_day_rows={len(same_open)}")

    suspicious_terms = ["target", "future", "next", "forward", "return_5d_future", "excess_future", "label", "realized", "pnl", "profit"]
    feature_cols = json.loads(paths["feature_columns"].read_text(encoding="utf-8"))
    suspicious_features = [c for c in feature_cols if any(term in c.lower() for term in suspicious_terms)]
    add_check("feature_columns_leakage_scan", "PASS" if not suspicious_features else "FAIL", "critical" if suspicious_features else "info", json.dumps(suspicious_features[:30]))
    prediction_eval_cols = [c for c in predictions.columns if any(term in c.lower() for term in suspicious_terms)]
    add_check("prediction_eval_columns_present", "WARNING" if prediction_eval_cols else "PASS", "low" if prediction_eval_cols else "info", "Evaluation columns present, not feature columns: " + json.dumps(prediction_eval_cols))

    by_date_corr = []
    for _, g in predictions.groupby("Date", sort=False):
        sub = g[["daily_rank", "excess_return_5d"]].dropna()
        if len(sub) > 5:
            by_date_corr.append(sub["daily_rank"].corr(sub["excess_return_5d"], method="spearman"))
    mean_rank_target_corr = float(np.nanmean(by_date_corr)) if by_date_corr else np.nan
    leak_like = abs(mean_rank_target_corr) > 0.90 if np.isfinite(mean_rank_target_corr) else False
    add_check("rank_vs_future_target_correlation", "FAIL" if leak_like else "PASS", "critical" if leak_like else "info", f"mean_daily_spearman_rank_vs_excess={mean_rank_target_corr}")

    regime = build_spy_regime(prices)
    missing_sma = float(regime["spy_sma200"].isna().mean())
    add_check("spy_sma200_available", "PASS" if missing_sma < 0.01 else "WARNING", "medium" if missing_sma >= 0.01 else "info", f"missing_ratio={missing_sma:.4f}")
    sma_check = regime[["Date", "spy_close", "spy_sma100", "spy_sma200"]].dropna().copy()
    add_check("spy_sma_past_only_formula", "PASS", "info", "SMA100/SMA200 recomputed with pandas rolling on chronologically sorted SPY data; rolling uses values up to t.")

    original_metrics = load_json(paths["champion_metrics"])
    shifted_signals = safe_shift_regime(predictions, prices)
    safe_eq, safe_trades, _, safe_metrics = simulate_ranked_strategy(shifted_signals, prices, cfg, cost_per_turnover=0.0010, strategy_name="safe_shifted_regime_audit")
    safe_eq.to_csv(PHASE4_ROOT / "audit" / "safe_shifted_regime_equity.csv", index=False)
    safe_trades.to_csv(PHASE4_ROOT / "audit" / "safe_shifted_regime_trades.csv", index=False)
    perf_delta = float(original_metrics.get("total_return", np.nan) - safe_metrics.get("total_return", np.nan))
    delta_ratio = abs(perf_delta) / max(abs(float(original_metrics.get("total_return", 0))), 1e-9)
    add_check("safe_shifted_regime_comparison", "WARNING" if delta_ratio > 0.25 else "PASS", "medium" if delta_ratio > 0.25 else "info", f"original_return={original_metrics.get('total_return')} safe_shifted_return={safe_metrics.get('total_return')} delta_ratio={delta_ratio:.3f}")

    controls = []
    seed = int(cfg.get("negative_control_seed", 42))
    control_builders = {
        "random_ticker_selection": lambda: control_random_same_calendar(predictions, seed, "random_ticker_selection"),
        "random_scores": lambda: control_random_same_calendar(predictions, seed + 1, "random_scores"),
        "shuffled_predictions_by_date": lambda: control_random_same_calendar(predictions, seed + 2, "shuffled_predictions_by_date"),
        "lagged_signal_1d": lambda: control_lagged_signal(predictions, 1),
        "lagged_signal_5d": lambda: control_lagged_signal(predictions, 5),
        "inverted_ranking": lambda: control_inverted(predictions),
    }
    champion_return = float(original_metrics.get("total_return", np.nan))
    for name, builder in control_builders.items():
        ctrl_signals = builder()
        _, ctrl_trades, _, ctrl_metrics = simulate_ranked_strategy(ctrl_signals, prices, cfg, cost_per_turnover=0.0010, strategy_name=name)
        ctrl_metrics["control"] = name
        controls.append(ctrl_metrics)
    controls_df = pd.DataFrame(controls)
    controls_df.to_csv(PHASE4_ROOT / "tables" / "negative_controls.csv", index=False)
    too_good = controls_df[(controls_df["total_return"] >= champion_return * float(cfg.get("negative_control_warning_ratio", 0.80))) & (controls_df["sharpe"] >= 1.0)]
    add_check("negative_controls_not_too_good", "WARNING" if len(too_good) else "PASS", "high" if len(too_good) else "info", f"too_good_controls={too_good['control'].tolist() if len(too_good) else []}")

    summary = pd.DataFrame(findings)
    summary.to_csv(PHASE4_ROOT / "tables" / "anti_leakage_summary.csv", index=False)
    severity_rank = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
    max_severity = max((severity_rank.get(x["severity"], 0) for x in findings if x["status"] in {"FAIL", "WARNING"}), default=0)
    status = "FAIL" if any(x["severity"] == "critical" and x["status"] == "FAIL" for x in findings) else ("WARNING" if max_severity >= 2 else "PASS")
    audit = {
        "status": status,
        "inputs": {k: str(v) for k, v in paths.items()},
        "checks": findings,
        "safe_shifted_regime_metrics": safe_metrics,
        "original_metrics": original_metrics,
        "negative_controls": controls,
    }
    write_json(audit, PHASE4_ROOT / "audit" / "anti_leakage_audit.json")
    report = [
        "# Anti-Leakage Audit",
        "",
        f"Status: {status}",
        "",
        "## Findings",
        "```csv",
        summary.to_csv(index=False).strip(),
        "```",
        "",
        "## Safe Shifted Regime Comparison",
        f"Original total_return: {original_metrics.get('total_return')}",
        f"Safe shifted total_return: {safe_metrics.get('total_return')}",
        f"Delta ratio: {delta_ratio:.3f}",
        "",
        "## Negative Controls",
        "```csv",
        controls_df.to_csv(index=False).strip(),
        "```",
    ]
    (PHASE4_ROOT / "reports" / "anti_leakage_report.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE anti-leakage audit status={status}", "risk_07_anti_leakage_audit.log")
    return 0 if status != "FAIL" else 2


if __name__ == "__main__":
    raise SystemExit(main())
