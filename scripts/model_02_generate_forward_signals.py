#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from model_signal_builder import (
    DATA_ROOT,
    MODEL_ROOT,
    add_universe_metadata,
    build_signals,
    clean_feature_frame,
    ensure_model_dirs,
    load_signal_config,
    load_training_config,
    log_event,
    read_parquet_selected,
    validate_feature_columns,
)


def load_models(mode: str):
    try:
        from catboost import CatBoostClassifier, CatBoostRegressor
    except ImportError as exc:
        raise SystemExit("catboost non installato. Esegui: pip install -r requirements.txt") from exc

    model_dir = MODEL_ROOT / "models" / mode
    regressor = CatBoostRegressor()
    regressor.load_model(model_dir / "regressor.cbm")
    clf_path = model_dir / "top20_classifier.cbm"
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
    log_path = MODEL_ROOT / "logs" / f"forward_{args.mode}.log"
    log_event(f"START forward mode={args.mode}", log_path)

    config = load_training_config()
    signal_config = load_signal_config()
    feature_path = MODEL_ROOT / "models" / args.mode / "feature_columns.json"
    feature_columns = json.loads(feature_path.read_text(encoding="utf-8"))
    validate_feature_columns(feature_columns)

    forward = read_parquet_selected(DATA_ROOT / "ml_ready" / "forward.parquet", feature_columns, [config["regression_target"], config["binary_target"]])
    x_forward = clean_feature_frame(forward, feature_columns)
    regressor, classifier = load_models(args.mode)
    pred = regressor.predict(x_forward)
    probability = classifier.predict_proba(x_forward)[:, 1] if classifier is not None else None

    base_cols = [
        "Date", "ticker", "Close", "future_return_5d", "excess_return_5d",
        "target_top_20pct_5d", "target_buy_hold_sell_5d",
    ]
    pred_df = forward[[c for c in base_cols if c in forward.columns]].copy()
    pred_df["predicted_excess_return_5d"] = pred
    pred_df["probability_top_20pct"] = probability if probability is not None else np.nan
    signals = build_signals(pred_df, signal_config)
    signals = add_universe_metadata(signals)

    pred_dir = MODEL_ROOT / "predictions" / args.mode
    signal_dir = MODEL_ROOT / "signals" / args.mode
    report_dir = MODEL_ROOT / "reports" / args.mode
    pred_df.to_parquet(pred_dir / "forward_predictions.parquet", index=False)
    signals.to_parquet(signal_dir / "signal_history.parquet", index=False)

    latest_date = signals["Date"].max()
    latest = signals[signals["Date"] == latest_date].sort_values("daily_rank").copy()
    wanted = [
        "Date", "ticker", "company_name", "sector", "Close",
        "predicted_excess_return_5d", "probability_top_20pct",
        "predicted_excess_rank_pct", "daily_rank", "daily_rank_pct",
        "signal_score", "confidence", "final_signal", "signal_strength",
    ]
    latest = latest[[c for c in wanted if c in latest.columns]]
    latest.to_csv(signal_dir / "latest_signals.csv", index=False)
    latest.to_parquet(signal_dir / "latest_signals.parquet", index=False)

    summary = latest["final_signal"].value_counts(dropna=False).rename_axis("final_signal").reset_index(name="count")
    summary["latest_date"] = latest_date
    summary.to_csv(report_dir / "forward_signal_summary.csv", index=False)

    top20 = latest.head(20)[["ticker", "daily_rank", "signal_score", "confidence", "final_signal", "signal_strength", "predicted_excess_return_5d"]]
    log_event(f"latest_date={latest_date} tickers={len(latest)} distribution={latest['final_signal'].value_counts().to_dict()}", log_path)
    log_event("top20_buy=" + top20.to_json(orient="records"), log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
