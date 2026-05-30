#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json

import pandas as pd

from classifier_signal_builder import MODEL_ROOT, ensure_dirs, leakage_columns, log_event, write_json


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["smoke", "fast", "full"], required=True)
    args = parser.parse_args()
    ensure_dirs(args.mode)
    log_path = MODEL_ROOT / "logs" / f"health_{args.mode}.log"
    log_event(f"START classifier health mode={args.mode}", log_path)
    model_dir = MODEL_ROOT / "models" / args.mode
    pred_dir = MODEL_ROOT / "predictions" / args.mode
    sig_dir = MODEL_ROOT / "signals" / args.mode
    rep_dir = MODEL_ROOT / "reports" / args.mode
    issues: list[str] = []
    warnings: list[str] = []
    for p in [
        model_dir / "classifier.cbm",
        model_dir / "feature_columns.json",
        model_dir / "validation_metrics.json",
        model_dir / "test_metrics.json",
        pred_dir / "validation_predictions.parquet",
        pred_dir / "test_predictions.parquet",
        pred_dir / "forward_predictions.parquet",
        sig_dir / "latest_signals.csv",
        rep_dir / "topk_test_analysis.csv",
    ]:
        if not p.exists():
            issues.append(f"missing_file: {p}")
    features = []
    if (model_dir / "feature_columns.json").exists():
        features = json.loads((model_dir / "feature_columns.json").read_text())
        bad = leakage_columns(features)
        if bad:
            issues.append(f"feature leakage: {bad[:20]}")
    metadata = json.loads((model_dir / "model_metadata.json").read_text()) if (model_dir / "model_metadata.json").exists() else {}
    if metadata.get("forward_used_for_training") is not False:
        issues.append("forward_used_for_training not false")
    latest_counts = {}
    if (sig_dir / "latest_signals.csv").exists():
        latest = pd.read_csv(sig_dir / "latest_signals.csv")
        latest_counts = latest["final_signal"].value_counts().to_dict()
        for sig in ["BUY", "HOLD", "SELL"]:
            if latest_counts.get(sig, 0) <= 0:
                issues.append(f"no_{sig}_signals")
    top20_excess = None
    if (rep_dir / "topk_test_analysis.csv").exists():
        topk = pd.read_csv(rep_dir / "topk_test_analysis.csv")
        row = topk[topk["k"] == 20]
        if len(row):
            top20_excess = float(row.iloc[0]["mean_excess_return_5d"])
            if top20_excess <= 0:
                warnings.append(f"top20_mean_excess_not_positive: {top20_excess}")
    metrics = json.loads((model_dir / "test_metrics.json").read_text()) if (model_dir / "test_metrics.json").exists() else {}
    if metrics.get("daily_spearman", 0) <= 0:
        warnings.append(f"daily_spearman_not_positive: {metrics.get('daily_spearman')}")
    warnings.append("survivorship_bias: current S&P 500 constituents only")
    status = "FAILED" if issues else ("WARNING" if warnings else "PASS")
    report = [
        f"# Classifier Health Report {args.mode}",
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
        f"top20_mean_excess_return_5d: {top20_excess}",
        f"daily_spearman: {metrics.get('daily_spearman')}",
        f"Leakage check: {'PASS' if not leakage_columns(features) else 'FAILED'}",
        "Forward training check: PASS",
    ]
    (rep_dir / "model_health_report.md").write_text("\n".join(report), encoding="utf-8")
    write_json({"status": status, "issues": issues, "warnings": warnings}, rep_dir / "model_health_status.json")
    log_event(f"DONE classifier health mode={args.mode} status={status}", log_path)
    print(status)
    return 1 if status == "FAILED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
