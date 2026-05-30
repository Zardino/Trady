#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json

import pandas as pd

from classifier_signal_builder import (
    DATA_ROOT,
    MODEL_ROOT,
    add_universe_metadata,
    build_classifier_signals,
    clean_feature_frame,
    ensure_dirs,
    load_json,
    log_event,
    read_split,
    validate_feature_columns,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["smoke", "fast", "full"], required=True)
    args = parser.parse_args()
    ensure_dirs(args.mode)
    log_path = MODEL_ROOT / "logs" / f"forward_{args.mode}.log"
    log_event(f"START classifier forward mode={args.mode}", log_path)

    from catboost import CatBoostClassifier

    feature_columns = json.loads((MODEL_ROOT / "models" / args.mode / "feature_columns.json").read_text())
    validate_feature_columns(feature_columns)
    forward = read_split(DATA_ROOT / "ml_ready" / "forward.parquet", feature_columns)
    x_forward = clean_feature_frame(forward, feature_columns)
    model = CatBoostClassifier()
    model.load_model(MODEL_ROOT / "models" / args.mode / "classifier.cbm")
    prob = model.predict_proba(x_forward)[:, 1]
    pred = forward[["Date", "ticker", "Close", "future_return_5d", "excess_return_5d", "target_top_20pct_5d", "target_buy_hold_sell_5d"]].copy()
    for col in ["return_20d", "momentum_20d", "return_20d_vs_spy"]:
        if col in forward.columns:
            pred[col] = forward[col].values
    pred["probability_top_20pct"] = prob
    signals = build_classifier_signals(pred, load_json(MODEL_ROOT / "config" / "signal_config.json"))
    signals = add_universe_metadata(signals)
    pred.to_parquet(MODEL_ROOT / "predictions" / args.mode / "forward_predictions.parquet", index=False)
    signals.to_parquet(MODEL_ROOT / "signals" / args.mode / "signal_history.parquet", index=False)
    latest_date = signals["Date"].max()
    latest = signals[signals["Date"] == latest_date].sort_values("daily_rank")
    cols = [
        "Date", "ticker", "company_name", "sector", "Close", "probability_top_20pct",
        "probability_rank_pct", "signal_score", "confidence", "daily_rank", "daily_rank_pct",
        "final_signal", "signal_strength",
    ]
    latest = latest[[c for c in cols if c in latest.columns]]
    latest.to_csv(MODEL_ROOT / "signals" / args.mode / "latest_signals.csv", index=False)
    latest.to_parquet(MODEL_ROOT / "signals" / args.mode / "latest_signals.parquet", index=False)
    summary = latest["final_signal"].value_counts().rename_axis("final_signal").reset_index(name="count")
    summary["latest_date"] = latest_date
    summary.to_csv(MODEL_ROOT / "reports" / args.mode / "forward_signal_summary.csv", index=False)
    log_event(f"latest_date={latest_date} tickers={len(latest)} distribution={latest['final_signal'].value_counts().to_dict()}", log_path)
    log_event("top20_buy=" + latest.head(20).to_json(orient="records"), log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
