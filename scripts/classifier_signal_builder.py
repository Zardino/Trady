#!/usr/bin/env python3
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT / "FULL_DATASET"
MODEL_ROOT = ROOT / "FULL_MODEL_CLASSIFIER"
TRAINING_CONFIG_PATH = MODEL_ROOT / "config" / "training_config.json"
SIGNAL_CONFIG_PATH = MODEL_ROOT / "config" / "signal_config.json"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_dirs(mode: str | None = None) -> None:
    for d in [MODEL_ROOT / "logs", MODEL_ROOT / "models", MODEL_ROOT / "predictions", MODEL_ROOT / "signals", MODEL_ROOT / "reports"]:
        d.mkdir(parents=True, exist_ok=True)
    for m in ([mode] if mode else ["smoke", "fast", "full"]):
        for d in [MODEL_ROOT / "models" / m, MODEL_ROOT / "predictions" / m, MODEL_ROOT / "signals" / m, MODEL_ROOT / "reports" / m]:
            d.mkdir(parents=True, exist_ok=True)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=str), encoding="utf-8")


def log_event(message: str, log_path: Path) -> None:
    line = f"{utc_now_iso()} {message}"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def leakage_columns(columns: list[str]) -> list[str]:
    return [c for c in columns if any(tok in c.lower() for tok in ("future", "target", "label"))]


def validate_feature_columns(columns: list[str]) -> None:
    bad = leakage_columns(columns)
    if bad:
        raise ValueError(f"feature leakage columns: {bad[:20]}")


def clean_feature_frame(df: pd.DataFrame, feature_columns: list[str]) -> pd.DataFrame:
    x = df[feature_columns].copy()
    x = x.apply(pd.to_numeric, errors="coerce")
    return x.replace([np.inf, -np.inf], np.nan)


def read_schema_columns(path: Path) -> list[str]:
    import pyarrow.parquet as pq

    return pq.ParquetFile(path).schema.names


def read_split(path: Path, feature_columns: list[str]) -> pd.DataFrame:
    base = [
        "Date", "ticker", "Close", "future_return_5d", "excess_return_5d",
        "target_top_20pct_5d", "target_buy_hold_sell_5d", "return_20d",
        "momentum_20d", "return_20d_vs_spy",
    ]
    available = set(read_schema_columns(path))
    selected = [c for c in dict.fromkeys(base + feature_columns) if c in available]
    df = pd.read_parquet(path, columns=selected)
    df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
    return df


def chronological_tail(df: pd.DataFrame, max_rows: int | None) -> pd.DataFrame:
    if max_rows is None or len(df) <= max_rows:
        return df
    return df.sort_values(["Date", "ticker"]).tail(max_rows).reset_index(drop=True)


def add_universe_metadata(df: pd.DataFrame) -> pd.DataFrame:
    path = DATA_ROOT / "universe" / "sp500_current_constituents.csv"
    if not path.exists() or "ticker" not in df.columns:
        return df
    out = df.copy()
    for col in ["company_name", "sector"]:
        if col in out.columns:
            out = out.drop(columns=[col])
    uni = pd.read_csv(path)
    keep = [c for c in ["ticker_yfinance", "company_name", "sector"] if c in uni.columns]
    meta = uni[keep].rename(columns={"ticker_yfinance": "ticker"}).drop_duplicates("ticker")
    return out.merge(meta, on="ticker", how="left")


def select_features(train: pd.DataFrame, feature_columns: list[str], config: dict[str, Any], mode: str) -> tuple[list[str], pd.DataFrame]:
    x = clean_feature_frame(train, feature_columns)
    rows: list[dict[str, Any]] = []
    selected: list[str] = []
    for col in feature_columns:
        nan_ratio = float(x[col].isna().mean())
        nunique = int(x[col].nunique(dropna=True))
        reason = ""
        include = True
        if nan_ratio > float(config["max_nan_ratio_feature"]):
            include = False
            reason = f"nan_ratio>{config['max_nan_ratio_feature']}"
        elif config.get("drop_constant_features", True) and nunique <= 1:
            include = False
            reason = "constant"
        if include:
            selected.append(col)
        rows.append({"feature": col, "nan_ratio": nan_ratio, "nunique": nunique, "included": include, "excluded_reason": reason})

    if config.get("drop_highly_correlated_features", True) and len(selected) > 1:
        sample_rows = min(int(config.get("correlation_sample_rows", 300000)), len(x))
        sample = x[selected].sample(sample_rows, random_state=42) if len(x) > sample_rows else x[selected]
        corr = sample.corr(numeric_only=True).abs()
        threshold = float(config.get("correlation_threshold", 0.97))
        to_drop: set[str] = set()
        cols = corr.columns.tolist()
        for i, c1 in enumerate(cols):
            if c1 in to_drop:
                continue
            for c2 in cols[i + 1:]:
                if c2 not in to_drop and pd.notna(corr.loc[c1, c2]) and corr.loc[c1, c2] >= threshold:
                    to_drop.add(c2)
        if to_drop:
            selected = [c for c in selected if c not in to_drop]
            for row in rows:
                if row["feature"] in to_drop:
                    row["included"] = False
                    row["excluded_reason"] = f"corr>={threshold}"
    report = pd.DataFrame(rows)
    report.to_csv(MODEL_ROOT / "reports" / mode / "feature_selection_report.csv", index=False)
    return selected, report


def build_classifier_signals(df: pd.DataFrame, signal_config: dict[str, Any]) -> pd.DataFrame:
    out = df.copy()
    out["Date"] = pd.to_datetime(out["Date"]).dt.tz_localize(None)
    out["probability_top_20pct"] = pd.to_numeric(out["probability_top_20pct"], errors="coerce")
    candidates = signal_config.get("momentum_baseline_candidates", [])
    momentum_col = next((c for c in candidates if c in out.columns), None)
    pieces: list[pd.DataFrame] = []
    weights = signal_config.get("signal_score_weights", {})
    sb = int(signal_config["strong_buy_rank_cutoff"])
    buy = int(signal_config["buy_rank_cutoff"])
    weak_sell = int(signal_config["weak_sell_rank_cutoff_from_bottom"])
    sell = int(signal_config["sell_rank_cutoff_from_bottom"])
    for _, g in out.groupby("Date", sort=True):
        g = g.copy()
        g["probability_rank_pct"] = g["probability_top_20pct"].rank(method="first", ascending=True, pct=True)
        if momentum_col:
            g["momentum_baseline_rank_pct"] = pd.to_numeric(g[momentum_col], errors="coerce").rank(method="first", ascending=True, pct=True).fillna(0.5)
            g["signal_score"] = (
                float(weights.get("probability_rank_pct", 0.70)) * g["probability_rank_pct"].fillna(0.0)
                + float(weights.get("probability_top20", 0.20)) * g["probability_top_20pct"].fillna(0.0)
                + float(weights.get("momentum_baseline_rank_pct", 0.10)) * g["momentum_baseline_rank_pct"].fillna(0.5)
            )
        else:
            g["momentum_baseline_rank_pct"] = np.nan
            g["signal_score"] = 0.80 * g["probability_rank_pct"].fillna(0.0) + 0.20 * g["probability_top_20pct"].fillna(0.0)
        prob_std = g["probability_top_20pct"].std(skipna=True)
        if pd.isna(prob_std) or prob_std == 0:
            g["confidence"] = 0.0
        else:
            z = (g["probability_top_20pct"] - g["probability_top_20pct"].mean(skipna=True)).abs() / prob_std
            g["confidence"] = np.tanh(z / 2.0).clip(0.0, 1.0)
        g = g.sort_values(["signal_score", "ticker"], ascending=[False, True]).copy()
        n = len(g)
        g["daily_rank"] = np.arange(1, n + 1)
        g["daily_rank_pct"] = g["daily_rank"] / max(n, 1)
        bottom_rank = n - g["daily_rank"] + 1
        g["final_signal"] = "HOLD"
        g["signal_strength"] = "HOLD"
        g.loc[g["daily_rank"] <= buy, "final_signal"] = "BUY"
        g.loc[g["daily_rank"] <= buy, "signal_strength"] = "BUY"
        g.loc[g["daily_rank"] <= sb, "signal_strength"] = "STRONG_BUY"
        g.loc[bottom_rank <= weak_sell, "final_signal"] = "SELL"
        g.loc[bottom_rank <= weak_sell, "signal_strength"] = "WEAK_SELL"
        g.loc[bottom_rank <= sell, "signal_strength"] = "SELL"
        pieces.append(g)
    return pd.concat(pieces, ignore_index=True).sort_values(["Date", "daily_rank"]).reset_index(drop=True)


def topk_analysis(signals: pd.DataFrame, ks: list[int] | None = None) -> pd.DataFrame:
    ks = ks or [5, 10, 20, 50]
    universe = signals.groupby("Date", sort=False)["future_return_5d"].mean()
    rows = []
    for k in ks:
        top = signals[signals["daily_rank"] <= k]
        daily_top = top.groupby("Date", sort=False)["future_return_5d"].mean()
        aligned = pd.concat([daily_top.rename("top"), universe.rename("universe")], axis=1).dropna()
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


def daily_spearman(signals: pd.DataFrame) -> float:
    from scipy.stats import spearmanr

    vals: list[float] = []
    for _, g in signals.groupby("Date", sort=False):
        sub = g[["probability_top_20pct", "excess_return_5d"]].dropna()
        if len(sub) > 2 and sub["probability_top_20pct"].nunique() > 1:
            corr = spearmanr(sub["probability_top_20pct"], sub["excess_return_5d"]).correlation
            if pd.notna(corr):
                vals.append(float(corr))
    return float(np.mean(vals)) if vals else math.nan


def global_spearman(signals: pd.DataFrame) -> float:
    from scipy.stats import spearmanr

    sub = signals[["probability_top_20pct", "excess_return_5d"]].dropna()
    if len(sub) < 3 or sub["probability_top_20pct"].nunique() < 2:
        return math.nan
    return float(spearmanr(sub["probability_top_20pct"], sub["excess_return_5d"]).correlation)


def signal_summary(signals: pd.DataFrame) -> pd.DataFrame:
    return signals.groupby("final_signal").agg(
        count=("ticker", "count"),
        mean_future_return_5d=("future_return_5d", "mean"),
        median_future_return_5d=("future_return_5d", "median"),
        win_rate=("future_return_5d", lambda s: float((s > 0).mean())),
        negative_rate=("future_return_5d", lambda s: float((s < 0).mean())),
        mean_excess_return_5d=("excess_return_5d", "mean"),
    ).reset_index()


def year_sector_topk(signals: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    enriched = add_universe_metadata(signals)
    top20 = enriched[enriched["daily_rank"] <= 20].copy()
    top20["year"] = top20["Date"].dt.year
    by_year = top20.groupby("year").agg(
        count=("ticker", "count"),
        mean_future_return_5d=("future_return_5d", "mean"),
        win_rate=("future_return_5d", lambda s: float((s > 0).mean())),
        mean_excess_return_5d=("excess_return_5d", "mean"),
    ).reset_index()
    by_sector = top20.groupby("sector").agg(
        count=("ticker", "count"),
        mean_future_return_5d=("future_return_5d", "mean"),
        win_rate=("future_return_5d", lambda s: float((s > 0).mean())),
        mean_excess_return_5d=("excess_return_5d", "mean"),
    ).reset_index().sort_values("count", ascending=False)
    return by_year, by_sector


def tail_file(path: Path, lines: int = 40) -> str:
    if not path.exists():
        return ""
    return "\n".join(path.read_text(encoding="utf-8", errors="ignore").splitlines()[-lines:])
