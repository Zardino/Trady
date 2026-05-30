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
    chronological_tail,
    clean_feature_frame,
    ensure_dirs,
    load_json,
    log_event,
    read_split,
    select_features,
    signal_summary,
    validate_feature_columns,
    write_json,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["smoke", "fast", "full"], required=True)
    args = parser.parse_args()
    ensure_dirs(args.mode)
    log_path = MODEL_ROOT / "logs" / f"train_{args.mode}.log"
    log_event(f"START classifier train mode={args.mode}", log_path)

    try:
        from catboost import CatBoostClassifier, Pool
    except ImportError as exc:
        raise SystemExit("catboost non installato. Esegui pip install -r requirements.txt") from exc

    config = load_json(MODEL_ROOT / "config" / "training_config.json")
    signal_config = load_json(MODEL_ROOT / "config" / "signal_config.json")
    mode_cfg = config["modes"][args.mode]
    feature_columns = json.loads((DATA_ROOT / "features" / "feature_columns.json").read_text())
    validate_feature_columns(feature_columns)

    train = read_split(DATA_ROOT / "ml_ready" / "train.parquet", feature_columns)
    validation = read_split(DATA_ROOT / "ml_ready" / "validation.parquet", feature_columns)
    train = chronological_tail(train, mode_cfg["max_train_rows"])
    validation = chronological_tail(validation, mode_cfg["max_validation_rows"])
    target = config["target"]
    for name, df in [("train", train), ("validation", validation)]:
        if target not in df.columns:
            raise ValueError(f"{target} missing in {name}")
        if df[target].isna().any():
            raise ValueError(f"{target} has NaN in {name}")
    feature_columns, feature_report = select_features(train, feature_columns, config, args.mode)
    log_event(f"rows train={len(train)} validation={len(validation)} features={len(feature_columns)}", log_path)

    x_train = clean_feature_frame(train, feature_columns)
    x_val = clean_feature_frame(validation, feature_columns)
    y_train = train[target].astype(int)
    y_val = validation[target].astype(int)
    params = dict(config["catboost_params"])
    params["iterations"] = int(mode_cfg["iterations"])
    if not config.get("use_class_weights", True):
        params.pop("auto_class_weights", None)
    model = CatBoostClassifier(**params)
    model.fit(Pool(x_train, y_train), eval_set=Pool(x_val, y_val), use_best_model=True)
    prob = model.predict_proba(x_val)[:, 1]

    pred = validation[["Date", "ticker", "Close", "target_top_20pct_5d", "future_return_5d", "excess_return_5d", "target_buy_hold_sell_5d"]].copy()
    for col in ["return_20d", "momentum_20d", "return_20d_vs_spy"]:
        if col in validation.columns:
            pred[col] = validation[col].values
    pred["probability_top_20pct"] = prob
    signals = build_classifier_signals(pred, signal_config)
    signals.to_parquet(MODEL_ROOT / "predictions" / args.mode / "validation_predictions.parquet", index=False)

    pred_label = (prob >= 0.5).astype(int)
    metrics = {
        "mode": args.mode,
        "train_rows": int(len(train)),
        "validation_rows": int(len(validation)),
        "feature_count": int(len(feature_columns)),
        "auc": float(roc_auc_score(y_val, prob)) if y_val.nunique() > 1 else math.nan,
        "logloss": float(log_loss(y_val, prob)),
        "average_precision": float(average_precision_score(y_val, prob)),
        "precision_top20": float(precision_score(y_val, pred_label, zero_division=0)),
        "recall_top20": float(recall_score(y_val, pred_label, zero_division=0)),
        "signal_distribution": signals["final_signal"].value_counts().to_dict(),
    }
    model_dir = MODEL_ROOT / "models" / args.mode
    model.save_model(model_dir / "classifier.cbm")
    write_json(feature_columns, model_dir / "feature_columns.json")
    write_json(config, model_dir / "training_config.json")
    write_json(metrics, model_dir / "validation_metrics.json")
    write_json({
        "mode": args.mode,
        "trained_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "target": target,
        "forward_used_for_training": False,
        "feature_count": len(feature_columns),
    }, model_dir / "model_metadata.json")
    pd.DataFrame({"feature": feature_columns, "importance": model.get_feature_importance(Pool(x_val, y_val))}).sort_values("importance", ascending=False).to_csv(model_dir / "feature_importance.csv", index=False)
    report = [
        f"# Classifier Training Report {args.mode}",
        "",
        json.dumps(metrics, indent=2),
        "",
        "## Validation Signal Summary",
        "```csv",
        signal_summary(signals).to_csv(index=False).strip(),
        "```",
    ]
    (MODEL_ROOT / "reports" / args.mode / "training_report.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE classifier train mode={args.mode} metrics={metrics}", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
