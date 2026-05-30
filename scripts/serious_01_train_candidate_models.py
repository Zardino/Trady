#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, log_loss, roc_auc_score

from serious_model_utils import (
    SERIOUS_ROOT,
    build_signals,
    chronological_tail,
    clean_feature_frame,
    ensure_serious_dirs,
    evaluate_signals,
    log_event,
    prepare_prediction_frame,
    read_feature_columns,
    read_split,
    save_candidate_outputs,
    select_features,
    validate_feature_columns,
    write_json,
)


def train_classifier(name: str, params: dict, train: pd.DataFrame, validation: pd.DataFrame, test: pd.DataFrame, features: list[str], signal_config: dict, log_path: Path):
    from catboost import CatBoostClassifier, Pool

    model_dir = SERIOUS_ROOT / "models" / "candidates" / name
    model_dir.mkdir(parents=True, exist_ok=True)
    x_train = clean_feature_frame(train, features)
    x_val = clean_feature_frame(validation, features)
    y_train = train["target_top_20pct_5d"].astype(int)
    y_val = validation["target_top_20pct_5d"].astype(int)
    model = CatBoostClassifier(**params)
    log_event(f"TRAIN {name} rows={len(train)} validation={len(validation)} features={len(features)}", log_path)
    model.fit(Pool(x_train, y_train), eval_set=Pool(x_val, y_val), use_best_model=True)
    model.save_model(model_dir / "classifier.cbm")
    write_json(features, model_dir / "feature_columns.json")
    val_prob = model.predict_proba(x_val)[:, 1]
    val_metrics = {
        "auc": float(roc_auc_score(y_val, val_prob)) if y_val.nunique() > 1 else math.nan,
        "logloss": float(log_loss(y_val, val_prob)),
        "average_precision": float(average_precision_score(y_val, val_prob)),
    }
    write_json(val_metrics, model_dir / "validation_metrics.json")
    pd.DataFrame({"feature": features, "importance": model.get_feature_importance(Pool(x_val, y_val))}).sort_values("importance", ascending=False).to_csv(model_dir / "feature_importance.csv", index=False)
    x_test = clean_feature_frame(test, features)
    prob = model.predict_proba(x_test)[:, 1]
    pred = prepare_prediction_frame(test, prob)
    signals = build_signals(pred, signal_config)
    metrics = evaluate_signals(signals)
    metrics.update({"model_name": name, "model_type": "catboost_classifier", "feature_count": len(features), "validation_auc": val_metrics["auc"]})
    save_candidate_outputs(name, signals, metrics)
    write_json(metrics, model_dir / "test_metrics.json")
    return model, signals, metrics


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["fast"], default="fast")
    args = parser.parse_args()
    ensure_serious_dirs()
    log_path = SERIOUS_ROOT / "logs" / "serious_01_train_candidate_models.log"
    log_event(f"START candidate training mode={args.mode}", log_path)
    config = json.loads((SERIOUS_ROOT / "config" / "serious_training_config.json").read_text())
    signal_config = json.loads((SERIOUS_ROOT / "config" / "serious_signal_config.json").read_text())

    all_features = read_feature_columns()
    validate_feature_columns(all_features)
    extra = ["return_20d", "momentum_20d", "return_20d_vs_spy", "return_20d_vs_sector", "vix_close", "pct_above_sma200", "close_spy"]
    train = chronological_tail(read_split("train", all_features, extra), config["fast"]["max_train_rows"])
    validation = chronological_tail(read_split("validation", all_features, extra), config["fast"]["max_validation_rows"])
    test = read_split("test", all_features, extra)
    features, feature_report = select_features(
        train,
        all_features,
        float(config["max_nan_ratio_feature"]),
        bool(config["drop_constant_features"]),
        bool(config["drop_highly_correlated_features"]),
        float(config["correlation_threshold"]),
        int(config["correlation_sample_rows"]),
    )
    feature_report.to_csv(SERIOUS_ROOT / "reports" / "candidate_feature_selection_report.csv", index=False)
    log_event(f"selected_features={len(features)} from={len(all_features)}", log_path)

    base_params = dict(config["catboost_base_params"])
    candidates_done = []

    model_a_cfg = config["candidates"]["model_a_catboost_baseline"]
    params_a = dict(base_params, depth=model_a_cfg["depth"], l2_leaf_reg=model_a_cfg["l2_leaf_reg"], iterations=model_a_cfg["iterations"])
    model_a, signals_a, metrics_a = train_classifier("model_a_catboost_baseline", params_a, train, validation, test, features, signal_config, log_path)
    candidates_done.append(metrics_a)

    model_b_cfg = config["candidates"]["model_b_catboost_regularized"]
    params_b = dict(base_params, depth=model_b_cfg["depth"], l2_leaf_reg=model_b_cfg["l2_leaf_reg"], iterations=model_b_cfg["iterations"])
    _, _, metrics_b = train_classifier("model_b_catboost_regularized", params_b, train, validation, test, features, signal_config, log_path)
    candidates_done.append(metrics_b)

    from catboost import Pool

    model_c_cfg = config["candidates"]["model_c_importance_selected"]
    imp = pd.DataFrame({
        "feature": features,
        "importance": model_a.get_feature_importance(Pool(clean_feature_frame(validation, features), validation["target_top_20pct_5d"].astype(int))),
    }).sort_values("importance", ascending=False)
    top_features = imp.head(int(model_c_cfg["top_features"]))["feature"].tolist()
    params_c = dict(base_params, depth=model_c_cfg["depth"], l2_leaf_reg=model_c_cfg["l2_leaf_reg"], iterations=model_c_cfg["iterations"])
    _, _, metrics_c = train_classifier("model_c_importance_selected", params_c, train, validation, test, top_features, signal_config, log_path)
    candidates_done.append(metrics_c)

    ensemble = signals_a.copy()
    momentum_col = next((c for c in ["return_20d", "momentum_20d", "return_20d_vs_spy"] if c in ensemble.columns), None)
    if momentum_col:
        pieces = []
        for _, g in ensemble.groupby("Date", sort=True):
            g = g.copy()
            momentum_rank = pd.to_numeric(g[momentum_col], errors="coerce").rank(method="first", pct=True).fillna(0.5)
            g["probability_top_20pct"] = 0.75 * g["probability_top_20pct"] + 0.25 * momentum_rank
            pieces.append(g.drop(columns=[c for c in ["probability_rank_pct", "momentum_baseline_rank_pct", "signal_score", "confidence", "daily_rank", "daily_rank_pct", "final_signal", "signal_strength"] if c in g.columns]))
        ensemble = build_signals(pd.concat(pieces, ignore_index=True), signal_config)
    metrics_d = evaluate_signals(ensemble)
    metrics_d.update({"model_name": "model_d_ensemble_classifier_momentum", "model_type": "ensemble_score", "base_model": "model_a_catboost_baseline", "feature_count": len(features)})
    save_candidate_outputs("model_d_ensemble_classifier_momentum", ensemble, metrics_d)
    write_json(metrics_d, SERIOUS_ROOT / "models" / "candidates" / "model_d_ensemble_classifier_momentum" / "test_metrics.json")
    candidates_done.append(metrics_d)

    conservative_config = dict(signal_config)
    conservative_config["buy_rank_cutoff"] = 10
    conservative_config["weak_sell_rank_cutoff_from_bottom"] = 30
    base_pred = signals_a.drop(columns=[c for c in ["probability_rank_pct", "momentum_baseline_rank_pct", "signal_score", "confidence", "daily_rank", "daily_rank_pct", "final_signal", "signal_strength"] if c in signals_a.columns])
    conservative = build_signals(base_pred, conservative_config)
    metrics_f = evaluate_signals(conservative)
    metrics_f.update({"model_name": "model_f_conservative_signal", "model_type": "conservative_signal_overlay", "base_model": "model_a_catboost_baseline", "feature_count": len(features)})
    save_candidate_outputs("model_f_conservative_signal", conservative, metrics_f)
    write_json(metrics_f, SERIOUS_ROOT / "models" / "candidates" / "model_f_conservative_signal" / "test_metrics.json")
    candidates_done.append(metrics_f)

    ranker_skip = {
        "model_name": "model_e_catboost_ranker",
        "model_type": "catboost_ranker",
        "status": "skipped",
        "reason": "Best-effort skipped in fast runner to avoid unstable long Date-group ranker training before candidate shortlist.",
    }
    write_json(ranker_skip, SERIOUS_ROOT / "reports" / "model_e_catboost_ranker_metrics.json")
    pd.DataFrame(candidates_done).to_csv(SERIOUS_ROOT / "reports" / "candidate_metrics_raw.csv", index=False)
    log_event(f"DONE candidate training candidates={len(candidates_done)}", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

