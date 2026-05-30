#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from model_signal_builder import (
    DATA_ROOT,
    MODEL_ROOT,
    build_signals,
    classification_metrics,
    clean_feature_frame,
    daily_spearman,
    ensure_model_dirs,
    load_signal_config,
    load_training_config,
    log_event,
    read_parquet_selected,
    regression_metrics,
    signal_summary,
    topk_analysis,
    validate_feature_columns,
    write_json,
)


def load_models(mode: str):
    try:
        from catboost import CatBoostClassifier, CatBoostRegressor
    except ImportError as exc:
        raise SystemExit("catboost non installato. Esegui: pip install -r requirements.txt") from exc

    model_dir = MODEL_ROOT / "models" / mode
    reg_path = model_dir / "regressor.cbm"
    clf_path = model_dir / "top20_classifier.cbm"
    if not reg_path.exists():
        raise FileNotFoundError(reg_path)
    regressor = CatBoostRegressor()
    regressor.load_model(reg_path)
    classifier = None
    if clf_path.exists():
        classifier = CatBoostClassifier()
        classifier.load_model(clf_path)
    return regressor, classifier


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["smoke", "fast", "full"], required=True)
    args = parser.parse_args()
    ensure_model_dirs(args.mode)
    log_path = MODEL_ROOT / "logs" / f"eval_{args.mode}.log"
    log_event(f"START eval mode={args.mode}", log_path)

    config = load_training_config()
    signal_config = load_signal_config()
    feature_path = MODEL_ROOT / "models" / args.mode / "feature_columns.json"
    feature_columns = json.loads(feature_path.read_text(encoding="utf-8"))
    validate_feature_columns(feature_columns)

    test_path = DATA_ROOT / "ml_ready" / "test.parquet"
    test = read_parquet_selected(test_path, feature_columns, [config["regression_target"], config["binary_target"]])
    if test[config["regression_target"]].isna().any():
        raise ValueError("test contiene target regression NaN")
    x_test = clean_feature_frame(test, feature_columns)
    regressor, classifier = load_models(args.mode)
    pred = regressor.predict(x_test)
    probability = classifier.predict_proba(x_test)[:, 1] if classifier is not None else None

    base_cols = [
        "Date", "ticker", "Close", "future_return_5d", "excess_return_5d",
        "target_top_20pct_5d", "target_buy_hold_sell_5d",
    ]
    pred_df = test[[c for c in base_cols if c in test.columns]].copy()
    pred_df["predicted_excess_return_5d"] = pred
    pred_df["probability_top_20pct"] = probability if probability is not None else np.nan
    signals = build_signals(pred_df, signal_config)

    metrics = {
        "mode": args.mode,
        "test_rows": int(len(test)),
        "feature_count": int(len(feature_columns)),
        **regression_metrics(test[config["regression_target"]], pred),
        "daily_spearman": daily_spearman(signals),
        **classification_metrics(test[config["binary_target"]], probability),
        "signal_distribution": signals["final_signal"].value_counts(dropna=False).to_dict(),
        "target_distribution": test["target_buy_hold_sell_5d"].value_counts(dropna=False).to_dict(),
    }

    pred_dir = MODEL_ROOT / "predictions" / args.mode
    model_dir = MODEL_ROOT / "models" / args.mode
    report_dir = MODEL_ROOT / "reports" / args.mode
    signals.to_parquet(pred_dir / "test_predictions.parquet", index=False)
    write_json(metrics, model_dir / "test_metrics.json")
    summary = signal_summary(signals)
    topk = topk_analysis(signals, [5, 10, 20, 50])
    summary.to_csv(report_dir / "test_summary.csv", index=False)
    topk.to_csv(report_dir / "topk_test_analysis.csv", index=False)
    log_event(f"DONE eval mode={args.mode} metrics={metrics}", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
