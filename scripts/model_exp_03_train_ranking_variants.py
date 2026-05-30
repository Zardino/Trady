#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import os
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from model_signal_builder import build_signals, clean_feature_frame, topk_analysis, validate_feature_columns, write_json

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "FULL_MODEL_EXPERIMENTS"
DATA = ROOT / "FULL_DATASET"
MODEL = ROOT / "FULL_MODEL"
SIGNAL_CONFIG = json.loads((MODEL / "config" / "signal_config.json").read_text())


def ensure_dirs(variant: str | None = None) -> None:
    for p in [EXP / "models", EXP / "predictions", EXP / "reports", EXP / "logs"]:
        p.mkdir(parents=True, exist_ok=True)
    if variant:
        for p in [EXP / "models" / variant, EXP / "predictions" / variant, EXP / "reports" / variant]:
            p.mkdir(parents=True, exist_ok=True)


def load_data() -> tuple[list[str], pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    features = json.loads((DATA / "features" / "feature_columns.json").read_text())
    validate_feature_columns(features)
    base = ["Date", "ticker", "Close", "future_return_5d", "excess_return_5d", "daily_excess_rank_pct_5d", "target_top_20pct_5d", "target_buy_hold_sell_5d"]
    cols = list(dict.fromkeys(base + features))
    train = pd.read_parquet(DATA / "ml_ready" / "train.parquet", columns=cols).sort_values(["Date", "ticker"]).tail(500000)
    validation = pd.read_parquet(DATA / "ml_ready" / "validation.parquet", columns=cols).sort_values(["Date", "ticker"]).tail(100000)
    test = pd.read_parquet(DATA / "ml_ready" / "test.parquet", columns=cols)
    for df in [train, validation, test]:
        df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
    return features, train, validation, test


def daily_spearman(df: pd.DataFrame) -> float:
    vals = []
    for _, g in df.groupby("Date", sort=False):
        sub = g[["excess_return_5d", "predicted_excess_return_5d"]].dropna()
        if len(sub) > 2 and sub["predicted_excess_return_5d"].nunique() > 1:
            corr = spearmanr(sub["excess_return_5d"], sub["predicted_excess_return_5d"]).correlation
            if pd.notna(corr):
                vals.append(float(corr))
    return float(np.mean(vals)) if vals else math.nan


def global_spearman(df: pd.DataFrame) -> float:
    sub = df[["excess_return_5d", "predicted_excess_return_5d"]].dropna()
    if len(sub) < 3 or sub["predicted_excess_return_5d"].nunique() < 2:
        return math.nan
    return float(spearmanr(sub["excess_return_5d"], sub["predicted_excess_return_5d"]).correlation)


def evaluate_variant(variant: str, test_base: pd.DataFrame, score: np.ndarray, probability: np.ndarray | None = None) -> dict:
    ensure_dirs(variant)
    pred = test_base[["Date", "ticker", "Close", "future_return_5d", "excess_return_5d", "target_top_20pct_5d", "target_buy_hold_sell_5d"]].copy()
    pred["predicted_excess_return_5d"] = score
    pred["probability_top_20pct"] = probability if probability is not None else np.nan
    signals = build_signals(pred, SIGNAL_CONFIG)
    signals.to_parquet(EXP / "predictions" / variant / "test_predictions.parquet", index=False)
    topk = topk_analysis(signals, [5, 10, 20, 50])
    topk.to_csv(EXP / "reports" / variant / "topk_test_analysis.csv", index=False)
    summary = signals.groupby("final_signal").agg(
        count=("ticker", "count"),
        mean_future_return_5d=("future_return_5d", "mean"),
        win_rate=("future_return_5d", lambda s: float((s > 0).mean())),
        mean_excess_return_5d=("excess_return_5d", "mean"),
    ).reset_index()
    summary.to_csv(EXP / "reports" / variant / "signal_summary.csv", index=False)
    metrics = {
        "variant": variant,
        "global_spearman": global_spearman(signals),
        "daily_spearman": daily_spearman(signals),
        "buy_mean_excess_return_5d": float(summary.loc[summary["final_signal"] == "BUY", "mean_excess_return_5d"].iloc[0]) if (summary["final_signal"] == "BUY").any() else math.nan,
        "buy_win_rate": float(summary.loc[summary["final_signal"] == "BUY", "win_rate"].iloc[0]) if (summary["final_signal"] == "BUY").any() else math.nan,
        "signal_distribution": signals["final_signal"].value_counts().to_dict(),
    }
    write_json(metrics, EXP / "reports" / variant / "metrics.json")
    return metrics


def fit_regressor(name: str, target: str, features: list[str], train: pd.DataFrame, validation: pd.DataFrame, test: pd.DataFrame, params: dict) -> dict:
    from catboost import CatBoostRegressor, Pool

    ensure_dirs(name)
    x_train = clean_feature_frame(train, features)
    x_val = clean_feature_frame(validation, features)
    x_test = clean_feature_frame(test, features)
    y_train = train[target].astype(float)
    y_val = validation[target].astype(float)
    model = CatBoostRegressor(**params)
    model.fit(Pool(x_train, y_train), eval_set=Pool(x_val, y_val), use_best_model=True)
    model.save_model(EXP / "models" / name / "model.cbm")
    return evaluate_variant(name, test, model.predict(x_test))


def fit_classifier(name: str, features: list[str], train: pd.DataFrame, validation: pd.DataFrame, test: pd.DataFrame, params: dict) -> dict:
    from catboost import CatBoostClassifier, Pool

    ensure_dirs(name)
    x_train = clean_feature_frame(train, features)
    x_val = clean_feature_frame(validation, features)
    x_test = clean_feature_frame(test, features)
    y_train = train["target_top_20pct_5d"].astype(int)
    y_val = validation["target_top_20pct_5d"].astype(int)
    model = CatBoostClassifier(**params)
    model.fit(Pool(x_train, y_train), eval_set=Pool(x_val, y_val), use_best_model=True)
    model.save_model(EXP / "models" / name / "model.cbm")
    prob = model.predict_proba(x_test)[:, 1]
    return evaluate_variant(name, test, prob, prob)


def fit_ranker(name: str, features: list[str], train: pd.DataFrame, validation: pd.DataFrame, test: pd.DataFrame) -> dict:
    from catboost import CatBoostRanker, Pool

    ensure_dirs(name)
    train_sorted = train.sort_values(["Date", "ticker"]).copy()
    val_sorted = validation.sort_values(["Date", "ticker"]).copy()
    params = {
        "loss_function": "YetiRank",
        "iterations": 250,
        "learning_rate": 0.03,
        "depth": 6,
        "l2_leaf_reg": 20,
        "random_seed": 42,
        "verbose": 100,
        "allow_writing_files": False,
        "thread_count": -1,
    }
    train_pool = Pool(clean_feature_frame(train_sorted, features), train_sorted["daily_excess_rank_pct_5d"].astype(float), group_id=train_sorted["Date"].astype(str))
    val_pool = Pool(clean_feature_frame(val_sorted, features), val_sorted["daily_excess_rank_pct_5d"].astype(float), group_id=val_sorted["Date"].astype(str))
    model = CatBoostRanker(**params)
    model.fit(train_pool, eval_set=val_pool, use_best_model=False)
    model.save_model(EXP / "models" / name / "model.cbm")
    return evaluate_variant(name, test, model.predict(clean_feature_frame(test, features)))


def ensemble_variant(features: list[str], test: pd.DataFrame) -> dict:
    fast = pd.read_parquet(MODEL / "predictions" / "fast" / "test_predictions.parquet", columns=["Date", "ticker", "predicted_excess_return_5d", "probability_top_20pct"])
    fast["Date"] = pd.to_datetime(fast["Date"]).dt.tz_localize(None)
    df = test.merge(fast, on=["Date", "ticker"], how="left", suffixes=("", "_fast"))
    components = []
    for col in ["predicted_excess_return_5d", "probability_top_20pct", "return_20d", "return_20d_vs_sector"]:
        rank = df.groupby("Date")[col].rank(ascending=True, pct=True)
        components.append(rank.fillna(0.5))
    score = 0.35 * components[0] + 0.30 * components[1] + 0.20 * components[2] + 0.15 * components[3]
    return evaluate_variant("variant_e_simple_ensemble", test, score.to_numpy(), df["probability_top_20pct"].to_numpy())


def main() -> int:
    features, train, validation, test = load_data()
    variants = []
    def load_or_none(name: str) -> dict | None:
        path = EXP / "reports" / name / "metrics.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if not data.get("failed"):
                print(f"skip existing {name}")
                return data
        return None
    reg_params = {
        "loss_function": "RMSE",
        "eval_metric": "RMSE",
        "iterations": 350,
        "learning_rate": 0.025,
        "depth": 5,
        "l2_leaf_reg": 30,
        "random_seed": 42,
        "early_stopping_rounds": 80,
        "verbose": 100,
        "allow_writing_files": False,
        "thread_count": -1,
    }
    clf_params = {
        "loss_function": "Logloss",
        "eval_metric": "AUC",
        "iterations": 350,
        "learning_rate": 0.025,
        "depth": 5,
        "l2_leaf_reg": 30,
        "random_seed": 42,
        "early_stopping_rounds": 80,
        "verbose": 100,
        "allow_writing_files": False,
        "thread_count": -1,
    }
    variants.append(load_or_none("variant_a_regressor_excess_regularized") or fit_regressor("variant_a_regressor_excess_regularized", "excess_return_5d", features, train, validation, test, reg_params))
    variants.append(load_or_none("variant_b_regressor_daily_rank_pct") or fit_regressor("variant_b_regressor_daily_rank_pct", "daily_excess_rank_pct_5d", features, train, validation, test, reg_params))
    variants.append(load_or_none("variant_c_classifier_top20_only") or fit_classifier("variant_c_classifier_top20_only", features, train, validation, test, clf_params))
    try:
        ensure_dirs("variant_d_catboost_ranker")
        if os.environ.get("RUN_CATBOOST_RANKER") == "1":
            variants.append(load_or_none("variant_d_catboost_ranker") or fit_ranker("variant_d_catboost_ranker", features, train, validation, test))
        else:
            raise RuntimeError("skipped by default: set RUN_CATBOOST_RANKER=1 to run this slower best-effort variant")
    except Exception as exc:
        ensure_dirs("variant_d_catboost_ranker")
        write_json({"variant": "variant_d_catboost_ranker", "failed": True, "error": str(exc)}, EXP / "reports" / "variant_d_catboost_ranker" / "metrics.json")
        print(f"ranker failed: {exc}")
    variants.append(load_or_none("variant_e_simple_ensemble") or ensemble_variant(features, test))
    pd.DataFrame(variants).to_csv(EXP / "reports" / "variant_metrics_raw.csv", index=False)
    print("ranking variants completed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
