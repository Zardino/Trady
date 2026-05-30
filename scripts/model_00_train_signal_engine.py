#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from model_signal_builder import (
    DATA_ROOT,
    MODEL_ROOT,
    build_signals,
    chronological_tail,
    classification_metrics,
    clean_feature_frame,
    daily_spearman,
    drop_constant_features,
    ensure_model_dirs,
    load_feature_columns,
    load_signal_config,
    load_training_config,
    log_event,
    read_parquet_selected,
    regression_metrics,
    signal_summary,
    validate_feature_columns,
    write_json,
)


def require_catboost():
    try:
        from catboost import CatBoostClassifier, CatBoostRegressor, Pool
    except ImportError as exc:
        raise SystemExit("catboost non installato. Esegui: pip install -r requirements.txt") from exc
    return CatBoostRegressor, CatBoostClassifier, Pool


def mode_params(config: dict[str, Any], mode: str) -> dict[str, Any]:
    if mode not in config["modes"]:
        raise SystemExit(f"Mode non valida: {mode}")
    return config["modes"][mode]


def validate_inputs(train: pd.DataFrame, validation: pd.DataFrame, feature_columns: list[str], config: dict[str, Any]) -> None:
    validate_feature_columns(feature_columns)
    reg_target = config["regression_target"]
    bin_target = config["binary_target"]
    for name, df in [("train", train), ("validation", validation)]:
        if reg_target not in df.columns:
            raise ValueError(f"{name}: target {reg_target} mancante")
        if df[reg_target].isna().any():
            raise ValueError(f"{name}: target {reg_target} contiene NaN")
        if config.get("train_binary_model", True):
            if bin_target not in df.columns:
                raise ValueError(f"{name}: target {bin_target} mancante")
            if df[bin_target].isna().any():
                raise ValueError(f"{name}: target {bin_target} contiene NaN")
        missing = [c for c in feature_columns if c not in df.columns]
        if missing:
            raise ValueError(f"{name}: feature mancanti: {missing[:20]}")


def make_prediction_frame(df: pd.DataFrame, pred: np.ndarray, prob: np.ndarray | None) -> pd.DataFrame:
    base_cols = [
        "Date", "ticker", "Close", "future_return_5d", "excess_return_5d",
        "target_top_20pct_5d", "target_buy_hold_sell_5d",
    ]
    out = df[[c for c in base_cols if c in df.columns]].copy()
    out["predicted_excess_return_5d"] = pred
    out["probability_top_20pct"] = prob if prob is not None else np.nan
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["smoke", "fast", "full"], required=True)
    args = parser.parse_args()

    CatBoostRegressor, CatBoostClassifier, Pool = require_catboost()
    config = load_training_config()
    signal_config = load_signal_config()
    params = mode_params(config, args.mode)
    ensure_model_dirs(args.mode)
    log_path = MODEL_ROOT / "logs" / f"train_{args.mode}.log"
    log_event(f"START train mode={args.mode}", log_path)

    train_path = DATA_ROOT / "ml_ready" / "train.parquet"
    validation_path = DATA_ROOT / "ml_ready" / "validation.parquet"
    feature_path = DATA_ROOT / "features" / "feature_columns.json"
    for path in [train_path, validation_path, feature_path]:
        if not path.exists():
            raise FileNotFoundError(path)

    feature_columns = load_feature_columns(feature_path)
    targets = [config["regression_target"], config["binary_target"]]
    train = read_parquet_selected(train_path, feature_columns, targets)
    validation = read_parquet_selected(validation_path, feature_columns, targets)
    train = chronological_tail(train, params.get("max_train_rows"))
    validation = chronological_tail(validation, params.get("max_validation_rows"))
    validate_inputs(train, validation, feature_columns, config)
    log_event(f"loaded train={len(train)} validation={len(validation)} features={len(feature_columns)}", log_path)

    dropped_constant: list[str] = []
    if config.get("drop_constant_features", True):
        feature_columns, dropped_constant = drop_constant_features(train, feature_columns)
        log_event(f"constant_features_dropped={len(dropped_constant)}", log_path)

    x_train = clean_feature_frame(train, feature_columns)
    x_val = clean_feature_frame(validation, feature_columns)
    y_train = train[config["regression_target"]].astype(float)
    y_val = validation[config["regression_target"]].astype(float)

    reg_params = dict(config["regressor_params"])
    reg_params["iterations"] = int(params["regressor_iterations"])
    regressor = CatBoostRegressor(**reg_params)
    log_event("fit CatBoostRegressor", log_path)
    regressor.fit(Pool(x_train, y_train), eval_set=Pool(x_val, y_val), use_best_model=True)
    val_pred = regressor.predict(x_val)

    probability = None
    classifier = None
    classifier_metrics: dict[str, float] = {}
    if config.get("train_binary_model", True):
        yb_train = train[config["binary_target"]].astype(int)
        yb_val = validation[config["binary_target"]].astype(int)
        clf_params = dict(config["classifier_params"])
        clf_params["iterations"] = int(params["classifier_iterations"])
        classifier = CatBoostClassifier(**clf_params)
        log_event("fit CatBoostClassifier", log_path)
        classifier.fit(Pool(x_train, yb_train), eval_set=Pool(x_val, yb_val), use_best_model=True)
        probability = classifier.predict_proba(x_val)[:, 1]
        classifier_metrics = classification_metrics(yb_val, probability)

    pred_df = make_prediction_frame(validation, val_pred, probability)
    signal_df = build_signals(pred_df, signal_config)
    validation_metrics = {
        "mode": args.mode,
        "train_rows": int(len(train)),
        "validation_rows": int(len(validation)),
        "feature_count": int(len(feature_columns)),
        "dropped_constant_features": dropped_constant,
        **regression_metrics(validation[config["regression_target"]], val_pred),
        "daily_spearman": daily_spearman(signal_df),
        **classifier_metrics,
        "signal_distribution": signal_df["final_signal"].value_counts(dropna=False).to_dict(),
        "target_distribution": validation["target_buy_hold_sell_5d"].value_counts(dropna=False).to_dict(),
    }

    model_dir = MODEL_ROOT / "models" / args.mode
    pred_dir = MODEL_ROOT / "predictions" / args.mode
    report_dir = MODEL_ROOT / "reports" / args.mode
    regressor.save_model(model_dir / "regressor.cbm")
    if classifier is not None:
        classifier.save_model(model_dir / "top20_classifier.cbm")
    write_json(validation_metrics, model_dir / "validation_metrics.json")
    write_json(config, model_dir / "training_config.json")
    write_json({
        "mode": args.mode,
        "trained_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "regression_target": config["regression_target"],
        "binary_target": config["binary_target"],
        "train_binary_model": bool(config.get("train_binary_model", True)),
        "feature_count": len(feature_columns),
        "dropped_constant_features": dropped_constant,
        "forward_used_for_training": False,
    }, model_dir / "model_metadata.json")
    write_json(feature_columns, model_dir / "feature_columns.json")
    signal_df.to_parquet(pred_dir / "validation_predictions.parquet", index=False)

    fi_reg = pd.DataFrame({
        "feature": feature_columns,
        "importance": regressor.get_feature_importance(Pool(x_val, y_val)),
    }).sort_values("importance", ascending=False)
    fi_reg.to_csv(model_dir / "feature_importance_regressor.csv", index=False)
    if classifier is not None:
        fi_clf = pd.DataFrame({
            "feature": feature_columns,
            "importance": classifier.get_feature_importance(Pool(x_val, validation[config["binary_target"]].astype(int))),
        }).sort_values("importance", ascending=False)
        fi_clf.to_csv(model_dir / "feature_importance_classifier.csv", index=False)

    summary = signal_summary(signal_df)
    report = [
        f"# Training Report {args.mode}",
        "",
        f"- train_rows: {len(train)}",
        f"- validation_rows: {len(validation)}",
        f"- feature_count: {len(feature_columns)}",
        f"- rmse: {validation_metrics.get('rmse')}",
        f"- mae: {validation_metrics.get('mae')}",
        f"- spearman: {validation_metrics.get('spearman')}",
        f"- daily_spearman: {validation_metrics.get('daily_spearman')}",
        f"- auc: {validation_metrics.get('auc', math.nan)}",
        "",
        "## Validation Signal Summary",
        "```csv",
        summary.to_csv(index=False).strip(),
        "```",
    ]
    (report_dir / "training_report.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE train mode={args.mode} metrics={validation_metrics}", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
