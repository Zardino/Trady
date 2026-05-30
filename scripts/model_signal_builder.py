#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT / "FULL_DATASET"
MODEL_ROOT = ROOT / "FULL_MODEL"
TRAINING_CONFIG_PATH = MODEL_ROOT / "config" / "training_config.json"
SIGNAL_CONFIG_PATH = MODEL_ROOT / "config" / "signal_config.json"
VALID_MODES = {"smoke", "fast", "full"}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_model_dirs(mode: str | None = None) -> None:
    for d in [
        MODEL_ROOT / "config",
        MODEL_ROOT / "logs",
        MODEL_ROOT / "models",
        MODEL_ROOT / "predictions",
        MODEL_ROOT / "signals",
        MODEL_ROOT / "reports",
    ]:
        d.mkdir(parents=True, exist_ok=True)
    for m in ([mode] if mode else sorted(VALID_MODES)):
        for d in [
            MODEL_ROOT / "models" / m,
            MODEL_ROOT / "predictions" / m,
            MODEL_ROOT / "signals" / m,
            MODEL_ROOT / "reports" / m,
        ]:
            d.mkdir(parents=True, exist_ok=True)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=str), encoding="utf-8")


def load_training_config() -> dict[str, Any]:
    return load_json(TRAINING_CONFIG_PATH)


def load_signal_config() -> dict[str, Any]:
    return load_json(SIGNAL_CONFIG_PATH)


def log_event(message: str, log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    line = f"{utc_now_iso()} {message}"
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def leakage_columns(columns: list[str]) -> list[str]:
    bad_tokens = ("future", "target", "label")
    return [c for c in columns if any(tok in c.lower() for tok in bad_tokens)]


def validate_feature_columns(feature_columns: list[str]) -> None:
    bad = leakage_columns(feature_columns)
    if bad:
        raise ValueError(f"feature_columns contiene leakage: {bad[:20]}")


def load_feature_columns(path: Path | None = None) -> list[str]:
    p = path or (DATA_ROOT / "features" / "feature_columns.json")
    cols = json.loads(p.read_text(encoding="utf-8"))
    validate_feature_columns(cols)
    return list(cols)


def read_parquet_selected(path: Path, feature_columns: list[str], targets: list[str] | None = None) -> pd.DataFrame:
    targets = targets or []
    base = ["Date", "ticker", "Close", "future_return_5d", "excess_return_5d", "target_top_20pct_5d", "target_buy_hold_sell_5d"]
    columns = list(dict.fromkeys([*base, *feature_columns, *targets]))
    import pyarrow.parquet as pq

    available = pq.ParquetFile(path).schema.names
    selected = [c for c in columns if c in available]
    return pd.read_parquet(path, columns=selected)


def chronological_tail(df: pd.DataFrame, max_rows: int | None) -> pd.DataFrame:
    if max_rows is None or len(df) <= max_rows:
        return df
    out = df.sort_values(["Date", "ticker"]).tail(max_rows)
    return out.sort_values(["Date", "ticker"]).reset_index(drop=True)


def clean_feature_frame(df: pd.DataFrame, feature_columns: list[str]) -> pd.DataFrame:
    x = df[feature_columns].copy()
    x = x.apply(pd.to_numeric, errors="coerce")
    x = x.replace([np.inf, -np.inf], np.nan)
    return x


def drop_constant_features(train_df: pd.DataFrame, feature_columns: list[str]) -> tuple[list[str], list[str]]:
    x = clean_feature_frame(train_df, feature_columns)
    keep: list[str] = []
    dropped: list[str] = []
    for col in feature_columns:
        nunique = x[col].nunique(dropna=True)
        if nunique <= 1:
            dropped.append(col)
        else:
            keep.append(col)
    return keep, dropped


def regression_metrics(y_true: pd.Series, y_pred: np.ndarray) -> dict[str, float]:
    from scipy.stats import spearmanr
    from sklearn.metrics import mean_absolute_error, mean_squared_error

    mask = y_true.notna() & pd.Series(y_pred, index=y_true.index).notna()
    yt = y_true[mask].astype(float)
    yp = np.asarray(y_pred)[mask.to_numpy()]
    if len(yt) == 0:
        return {"rmse": math.nan, "mae": math.nan, "spearman": math.nan}
    mse = mean_squared_error(yt, yp)
    return {
        "rmse": float(math.sqrt(mse)),
        "mae": float(mean_absolute_error(yt, yp)),
        "spearman": float(spearmanr(yt, yp).correlation) if len(yt) > 2 else math.nan,
    }


def daily_spearman(df: pd.DataFrame, target: str = "excess_return_5d", pred: str = "predicted_excess_return_5d") -> float:
    from scipy.stats import spearmanr

    vals: list[float] = []
    for _, g in df.groupby("Date", sort=False):
        sub = g[[target, pred]].dropna()
        if len(sub) > 2:
            corr = spearmanr(sub[target], sub[pred]).correlation
            if pd.notna(corr):
                vals.append(float(corr))
    return float(np.mean(vals)) if vals else math.nan


def classification_metrics(y_true: pd.Series, probability: np.ndarray | None) -> dict[str, float]:
    if probability is None:
        return {}
    from sklearn.metrics import precision_score, recall_score, roc_auc_score

    mask = y_true.notna() & pd.Series(probability, index=y_true.index).notna()
    yt = y_true[mask].astype(int)
    yp = np.asarray(probability)[mask.to_numpy()]
    if len(yt) == 0 or yt.nunique() < 2:
        return {"auc": math.nan, "precision_top20": math.nan, "recall_top20": math.nan}
    pred_label = (yp >= 0.5).astype(int)
    return {
        "auc": float(roc_auc_score(yt, yp)),
        "precision_top20": float(precision_score(yt, pred_label, zero_division=0)),
        "recall_top20": float(recall_score(yt, pred_label, zero_division=0)),
    }


def add_universe_metadata(df: pd.DataFrame) -> pd.DataFrame:
    universe = DATA_ROOT / "universe" / "sp500_current_constituents.csv"
    if not universe.exists() or "ticker" not in df.columns:
        return df
    meta = pd.read_csv(universe)
    rename = {
        "ticker_yfinance": "ticker",
        "company_name": "company_name",
        "sector": "sector",
    }
    keep = [c for c in rename if c in meta.columns]
    if "ticker_yfinance" not in keep:
        return df
    meta = meta[keep].rename(columns=rename).drop_duplicates("ticker")
    return df.merge(meta, on="ticker", how="left")


def build_signals(df: pd.DataFrame, signal_config: dict[str, Any]) -> pd.DataFrame:
    required = {"Date", "ticker", "predicted_excess_return_5d"}
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"build_signals missing columns: {missing}")

    out = df.copy()
    out["Date"] = pd.to_datetime(out["Date"]).dt.tz_localize(None)
    out["predicted_excess_return_5d"] = pd.to_numeric(out["predicted_excess_return_5d"], errors="coerce")
    if "probability_top_20pct" not in out.columns:
        out["probability_top_20pct"] = np.nan
    out["probability_top_20pct"] = pd.to_numeric(out["probability_top_20pct"], errors="coerce")

    pieces: list[pd.DataFrame] = []
    weights = signal_config.get("signal_score_weights", {})
    w_rank = float(weights.get("predicted_excess_rank_pct", 0.55))
    w_prob = float(weights.get("probability_top20", 0.35))
    w_conf = float(weights.get("confidence", 0.10))
    buy_cutoff = int(signal_config.get("buy_rank_cutoff", 20))
    strong_buy_cutoff = int(signal_config.get("strong_buy_rank_cutoff", 5))
    sell_bottom = int(signal_config.get("sell_rank_cutoff_from_bottom", 20))
    weak_sell_bottom = int(signal_config.get("weak_sell_rank_cutoff_from_bottom", 50))

    for _, g in out.groupby("Date", sort=True):
        g = g.sort_values(["predicted_excess_return_5d", "ticker"], ascending=[False, True]).copy()
        n = len(g)
        g["daily_rank"] = np.arange(1, n + 1)
        g["daily_rank_pct"] = g["daily_rank"] / max(n, 1)
        g["predicted_excess_rank_pct"] = 1.0 - ((g["daily_rank"] - 1) / max(n - 1, 1))

        pred = g["predicted_excess_return_5d"].astype(float)
        sigma = pred.std(skipna=True)
        if pd.isna(sigma) or sigma == 0:
            g["confidence"] = 0.0
        else:
            z = (pred - pred.mean(skipna=True)).abs() / sigma
            g["confidence"] = np.tanh(z / 2.0).clip(0.0, 1.0)

        prob_component = g["probability_top_20pct"].fillna(g["predicted_excess_rank_pct"])
        g["signal_score"] = (
            w_rank * g["predicted_excess_rank_pct"].fillna(0.0)
            + w_prob * prob_component.fillna(0.0)
            + w_conf * g["confidence"].fillna(0.0)
        )
        bottom_rank = n - g["daily_rank"] + 1
        g["final_signal"] = "HOLD"
        g["signal_strength"] = "HOLD"
        g.loc[g["daily_rank"] <= buy_cutoff, "final_signal"] = "BUY"
        g.loc[g["daily_rank"] <= buy_cutoff, "signal_strength"] = "BUY"
        g.loc[g["daily_rank"] <= strong_buy_cutoff, "signal_strength"] = "STRONG_BUY"
        g.loc[bottom_rank <= weak_sell_bottom, "final_signal"] = "SELL"
        g.loc[bottom_rank <= weak_sell_bottom, "signal_strength"] = "WEAK_SELL"
        g.loc[bottom_rank <= sell_bottom, "signal_strength"] = "SELL"
        pieces.append(g)

    return pd.concat(pieces, ignore_index=True).sort_values(["Date", "daily_rank"]).reset_index(drop=True)


def topk_analysis(signals: pd.DataFrame, ks: list[int] | None = None) -> pd.DataFrame:
    ks = ks or [5, 10, 20, 50]
    rows: list[dict[str, Any]] = []
    daily_universe = signals.groupby("Date", sort=False)["future_return_5d"].mean()
    for k in ks:
        top = signals[signals["daily_rank"] <= k].copy()
        daily_top = top.groupby("Date", sort=False)["future_return_5d"].mean()
        aligned = pd.concat([daily_top.rename("top"), daily_universe.rename("universe")], axis=1).dropna()
        rows.append({
            "k": k,
            "count": int(len(top)),
            "mean_future_return_5d": float(top["future_return_5d"].mean()),
            "median_future_return_5d": float(top["future_return_5d"].median()),
            "win_rate": float((top["future_return_5d"] > 0).mean()),
            "mean_excess_return_5d": float(top["excess_return_5d"].mean()),
            "mean_daily_top_return": float(aligned["top"].mean()) if len(aligned) else math.nan,
            "mean_daily_universe_return": float(aligned["universe"].mean()) if len(aligned) else math.nan,
            "mean_daily_top_minus_universe": float((aligned["top"] - aligned["universe"]).mean()) if len(aligned) else math.nan,
        })
    return pd.DataFrame(rows)


def signal_summary(signals: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for signal_name, g in signals.groupby("final_signal", dropna=False):
        rows.append({
            "final_signal": signal_name,
            "count": int(len(g)),
            "mean_future_return_5d": float(g["future_return_5d"].mean()) if "future_return_5d" in g else math.nan,
            "median_future_return_5d": float(g["future_return_5d"].median()) if "future_return_5d" in g else math.nan,
            "win_rate": float((g["future_return_5d"] > 0).mean()) if "future_return_5d" in g else math.nan,
            "negative_rate": float((g["future_return_5d"] < 0).mean()) if "future_return_5d" in g else math.nan,
            "mean_excess_return_5d": float(g["excess_return_5d"].mean()) if "excess_return_5d" in g else math.nan,
        })
    return pd.DataFrame(rows).sort_values("final_signal")


def is_pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def terminate_pid(pid: int, timeout: float = 10.0) -> bool:
    if not is_pid_running(pid):
        return True
    os.kill(pid, signal.SIGTERM)
    start = time.time()
    while time.time() - start < timeout:
        if not is_pid_running(pid):
            return True
        time.sleep(0.5)
    os.kill(pid, signal.SIGKILL)
    return not is_pid_running(pid)


def tail_file(path: Path, lines: int = 200) -> str:
    if not path.exists():
        return ""
    content = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    return "\n".join(content[-lines:])


def main() -> int:
    parser = argparse.ArgumentParser(description="Utility module for PaperBot signal building.")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    if args.demo:
        df = pd.DataFrame({
            "Date": ["2026-01-01"] * 3,
            "ticker": ["A", "B", "C"],
            "predicted_excess_return_5d": [0.02, 0.01, -0.01],
        })
        print(build_signals(df, load_signal_config()).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
