#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math

import pandas as pd
from sklearn.metrics import average_precision_score, log_loss, precision_score, recall_score, roc_auc_score

from classifier_signal_builder import (
    DATA_ROOT,
    MODEL_ROOT,
    build_classifier_signals,
    clean_feature_frame,
    daily_spearman,
    ensure_dirs,
    global_spearman,
    load_json,
    log_event,
    read_split,
    signal_summary,
    topk_analysis,
    validate_feature_columns,
    write_json,
    year_sector_topk,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["smoke", "fast", "full"], required=True)
    args = parser.parse_args()
    ensure_dirs(args.mode)
    log_path = MODEL_ROOT / "logs" / f"eval_{args.mode}.log"
    log_event(f"START classifier eval mode={args.mode}", log_path)

    from catboost import CatBoostClassifier

    signal_config = load_json(MODEL_ROOT / "config" / "signal_config.json")
    feature_columns = json.loads((MODEL_ROOT / "models" / args.mode / "feature_columns.json").read_text())
    validate_feature_columns(feature_columns)
    test = read_split(DATA_ROOT / "ml_ready" / "test.parquet", feature_columns)
    x_test = clean_feature_frame(test, feature_columns)
    y = test["target_top_20pct_5d"].astype(int)
    model = CatBoostClassifier()
    model.load_model(MODEL_ROOT / "models" / args.mode / "classifier.cbm")
    prob = model.predict_proba(x_test)[:, 1]
    pred_label = (prob >= 0.5).astype(int)
    pred = test[["Date", "ticker", "Close", "target_top_20pct_5d", "future_return_5d", "excess_return_5d", "target_buy_hold_sell_5d"]].copy()
    for col in ["return_20d", "momentum_20d", "return_20d_vs_spy"]:
        if col in test.columns:
            pred[col] = test[col].values
    pred["probability_top_20pct"] = prob
    signals = build_classifier_signals(pred, signal_config)
    signals.to_parquet(MODEL_ROOT / "predictions" / args.mode / "test_predictions.parquet", index=False)
    summary = signal_summary(signals)
    topk = topk_analysis(signals, [5, 10, 20, 50])
    by_year, by_sector = year_sector_topk(signals)
    summary.to_csv(MODEL_ROOT / "reports" / args.mode / "test_summary.csv", index=False)
    topk.to_csv(MODEL_ROOT / "reports" / args.mode / "topk_test_analysis.csv", index=False)
    by_year.to_csv(MODEL_ROOT / "reports" / args.mode / "topk_by_year.csv", index=False)
    by_sector.to_csv(MODEL_ROOT / "reports" / args.mode / "topk_by_sector.csv", index=False)
    metrics = {
        "mode": args.mode,
        "test_rows": int(len(test)),
        "feature_count": int(len(feature_columns)),
        "auc": float(roc_auc_score(y, prob)) if y.nunique() > 1 else math.nan,
        "logloss": float(log_loss(y, prob)),
        "average_precision": float(average_precision_score(y, prob)),
        "precision_top20": float(precision_score(y, pred_label, zero_division=0)),
        "recall_top20": float(recall_score(y, pred_label, zero_division=0)),
        "global_spearman": global_spearman(signals),
        "daily_spearman": daily_spearman(signals),
        "signal_distribution": signals["final_signal"].value_counts().to_dict(),
    }
    write_json(metrics, MODEL_ROOT / "models" / args.mode / "test_metrics.json")
    log_event(f"DONE classifier eval mode={args.mode} metrics={metrics}", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
