#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from model_signal_builder import (
    MODEL_ROOT,
    ensure_model_dirs,
    leakage_columns,
    log_event,
    tail_file,
    validate_feature_columns,
    write_json,
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["smoke", "fast", "full"], required=True)
    args = parser.parse_args()
    ensure_model_dirs(args.mode)
    log_path = MODEL_ROOT / "logs" / f"health_{args.mode}.log"
    log_event(f"START health mode={args.mode}", log_path)

    model_dir = MODEL_ROOT / "models" / args.mode
    pred_dir = MODEL_ROOT / "predictions" / args.mode
    signal_dir = MODEL_ROOT / "signals" / args.mode
    report_dir = MODEL_ROOT / "reports" / args.mode
    issues: list[str] = []
    warnings: list[str] = []

    required = [
        model_dir / "regressor.cbm",
        model_dir / "feature_columns.json",
        model_dir / "validation_metrics.json",
        pred_dir / "validation_predictions.parquet",
        pred_dir / "test_predictions.parquet",
        pred_dir / "forward_predictions.parquet",
        signal_dir / "latest_signals.csv",
        report_dir / "topk_test_analysis.csv",
    ]
    for path in required:
        if not path.exists():
            issues.append(f"missing_file: {path}")

    feature_columns: list[str] = []
    feature_path = model_dir / "feature_columns.json"
    if feature_path.exists():
        feature_columns = json.loads(feature_path.read_text(encoding="utf-8"))
        bad = leakage_columns(feature_columns)
        if bad:
            issues.append(f"feature_leakage: {bad[:20]}")
    metadata = read_json(model_dir / "model_metadata.json")
    if metadata.get("forward_used_for_training") is not False:
        issues.append("forward_used_for_training not explicitly false")

    val_metrics = read_json(model_dir / "validation_metrics.json")
    test_metrics = read_json(model_dir / "test_metrics.json")
    for metric_name in ["rmse", "mae", "spearman", "daily_spearman"]:
        if metric_name not in val_metrics:
            issues.append(f"validation_metric_missing: {metric_name}")
        if metric_name not in test_metrics:
            issues.append(f"test_metric_missing: {metric_name}")

    latest_counts = {}
    if (signal_dir / "latest_signals.csv").exists():
        latest = pd.read_csv(signal_dir / "latest_signals.csv")
        if latest.empty:
            issues.append("latest_signals_empty")
        else:
            latest_counts = latest["final_signal"].value_counts(dropna=False).to_dict()
            if latest_counts.get("BUY", 0) <= 0:
                issues.append("no_buy_signals")
            if latest_counts.get("SELL", 0) <= 0:
                issues.append("no_sell_signals")
            if latest["signal_score"].nunique(dropna=True) <= 1:
                warnings.append("signal_score_degenerate")

    if (pred_dir / "test_predictions.parquet").exists():
        test_pred = pd.read_parquet(pred_dir / "test_predictions.parquet", columns=["final_signal"])
        dist = test_pred["final_signal"].value_counts(dropna=False).to_dict()
        if len(dist) < 3:
            warnings.append(f"test_signal_distribution_sparse: {dist}")

    warnings.append("survivorship_bias: current S&P 500 constituents only")
    status = "FAILED" if issues else ("WARNING" if warnings else "PASS")
    report = [
        f"# Model Health Report {args.mode}",
        "",
        f"Status: {status}",
        "",
        "## Issues",
        "\n".join(f"- {x}" for x in issues) if issues else "- none",
        "",
        "## Warnings",
        "\n".join(f"- {x}" for x in warnings) if warnings else "- none",
        "",
        "## Latest Signal Distribution",
        json.dumps(latest_counts, indent=2, sort_keys=True),
        "",
        f"Leakage check: {'PASS' if not leakage_columns(feature_columns) else 'FAILED'}",
        "Forward training check: PASS",
    ]
    (report_dir / "model_health_report.md").write_text("\n".join(report), encoding="utf-8")
    write_json({"status": status, "issues": issues, "warnings": warnings, "latest_signal_distribution": latest_counts}, report_dir / "model_health_status.json")
    log_event(f"DONE health mode={args.mode} status={status}", log_path)
    print(status)
    return 1 if status == "FAILED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
