#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT / "FULL_DATASET"
BASELINE_ROOT = ROOT / "FULL_MODEL_CLASSIFIER"
SERIOUS_ROOT = ROOT / "SERIOUS_MODEL"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_serious_dirs() -> None:
    dirs = [
        SERIOUS_ROOT / "config",
        SERIOUS_ROOT / "models" / "candidates",
        SERIOUS_ROOT / "models" / "champion",
        SERIOUS_ROOT / "predictions" / "validation",
        SERIOUS_ROOT / "predictions" / "test",
        SERIOUS_ROOT / "predictions" / "forward",
        SERIOUS_ROOT / "signals" / "validation",
        SERIOUS_ROOT / "signals" / "test",
        SERIOUS_ROOT / "signals" / "forward",
        SERIOUS_ROOT / "backtests" / "reports",
        SERIOUS_ROOT / "reports",
        SERIOUS_ROOT / "logs",
    ]
    for name in ["strategy_top5", "strategy_top10", "strategy_top20", "strategy_confidence", "strategy_risk_filtered"]:
        dirs.append(SERIOUS_ROOT / "backtests" / name)
    for d in dirs:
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


def tail_file(path: Path, lines: int = 60) -> str:
    if not path.exists():
        return ""
    return "\n".join(path.read_text(encoding="utf-8", errors="ignore").splitlines()[-lines:])


def leakage_columns(columns: list[str]) -> list[str]:
    return [c for c in columns if any(tok in c.lower() for tok in ("future", "target", "label"))]


def validate_feature_columns(columns: list[str]) -> None:
    bad = leakage_columns(columns)
    if bad:
        raise ValueError(f"feature leakage columns: {bad[:20]}")


def read_schema_columns(path: Path) -> list[str]:
    import pyarrow.parquet as pq

    return pq.ParquetFile(path).schema.names


def base_columns() -> list[str]:
    return [
        "Date", "ticker", "Open", "High", "Low", "Close", "Volume",
        "future_return_5d", "excess_return_5d", "daily_excess_rank_pct_5d",
        "target_top_20pct_5d", "target_buy_hold_sell_5d",
    ]


def read_feature_columns() -> list[str]:
    columns = json.loads((DATA_ROOT / "features" / "feature_columns.json").read_text(encoding="utf-8"))
    validate_feature_columns(columns)
    return columns


def read_split(split: str, feature_columns: list[str], extra_columns: list[str] | None = None) -> pd.DataFrame:
    path = DATA_ROOT / "ml_ready" / f"{split}.parquet"
    available = set(read_schema_columns(path))
    selected = [c for c in dict.fromkeys(base_columns() + (extra_columns or []) + feature_columns) if c in available]
    df = pd.read_parquet(path, columns=selected)
    df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
    return df


def chronological_tail(df: pd.DataFrame, max_rows: int | None) -> pd.DataFrame:
    if max_rows is None or len(df) <= max_rows:
        return df
    return df.sort_values(["Date", "ticker"]).tail(max_rows).reset_index(drop=True)


def clean_feature_frame(df: pd.DataFrame, feature_columns: list[str]) -> pd.DataFrame:
    x = df[feature_columns].copy()
    x = x.apply(pd.to_numeric, errors="coerce")
    return x.replace([np.inf, -np.inf], np.nan)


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
    if not keep:
        return out
    meta = uni[keep].rename(columns={"ticker_yfinance": "ticker"}).drop_duplicates("ticker")
    return out.merge(meta, on="ticker", how="left")


def select_features(
    train: pd.DataFrame,
    feature_columns: list[str],
    max_nan_ratio: float,
    drop_constant: bool = True,
    drop_correlated: bool = True,
    corr_threshold: float = 0.97,
    corr_sample_rows: int = 300_000,
) -> tuple[list[str], pd.DataFrame]:
    x = clean_feature_frame(train, feature_columns)
    rows: list[dict[str, Any]] = []
    selected: list[str] = []
    for col in feature_columns:
        nan_ratio = float(x[col].isna().mean())
        nunique = int(x[col].nunique(dropna=True))
        include = True
        reason = ""
        if nan_ratio > max_nan_ratio:
            include = False
            reason = f"nan_ratio>{max_nan_ratio}"
        elif drop_constant and nunique <= 1:
            include = False
            reason = "constant"
        if include:
            selected.append(col)
        rows.append({"feature": col, "nan_ratio": nan_ratio, "nunique": nunique, "included": include, "excluded_reason": reason})
    if drop_correlated and len(selected) > 1:
        sample_rows = min(int(corr_sample_rows), len(x))
        sample = x[selected].sample(sample_rows, random_state=42) if len(x) > sample_rows else x[selected]
        corr = sample.corr(numeric_only=True).abs()
        to_drop: set[str] = set()
        cols = corr.columns.tolist()
        for i, c1 in enumerate(cols):
            if c1 in to_drop:
                continue
            for c2 in cols[i + 1:]:
                if c2 not in to_drop and pd.notna(corr.loc[c1, c2]) and corr.loc[c1, c2] >= corr_threshold:
                    to_drop.add(c2)
        if to_drop:
            selected = [c for c in selected if c not in to_drop]
            for row in rows:
                if row["feature"] in to_drop:
                    row["included"] = False
                    row["excluded_reason"] = f"corr>={corr_threshold}"
    return selected, pd.DataFrame(rows)


def build_signals(df: pd.DataFrame, signal_config: dict[str, Any]) -> pd.DataFrame:
    out = df.copy()
    out["Date"] = pd.to_datetime(out["Date"]).dt.tz_localize(None)
    out["probability_top_20pct"] = pd.to_numeric(out["probability_top_20pct"], errors="coerce")
    candidates = signal_config.get("momentum_baseline_candidates", [])
    momentum_col = next((c for c in candidates if c in out.columns), None)
    weights = signal_config.get("signal_score_weights", {})
    strong_buy = int(signal_config["strong_buy_rank_cutoff"])
    buy = int(signal_config["buy_rank_cutoff"])
    weak_sell = int(signal_config["weak_sell_rank_cutoff_from_bottom"])
    sell = int(signal_config["sell_rank_cutoff_from_bottom"])
    pieces: list[pd.DataFrame] = []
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
        std = g["probability_top_20pct"].std(skipna=True)
        if pd.isna(std) or std == 0:
            g["confidence"] = 0.0
        else:
            z = (g["probability_top_20pct"] - g["probability_top_20pct"].mean(skipna=True)).abs() / std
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
        g.loc[g["daily_rank"] <= strong_buy, "signal_strength"] = "STRONG_BUY"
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


def signal_summary(signals: pd.DataFrame) -> pd.DataFrame:
    return signals.groupby("final_signal").agg(
        count=("ticker", "count"),
        mean_future_return_5d=("future_return_5d", "mean"),
        median_future_return_5d=("future_return_5d", "median"),
        win_rate=("future_return_5d", lambda s: float((s > 0).mean())),
        negative_rate=("future_return_5d", lambda s: float((s < 0).mean())),
        mean_excess_return_5d=("excess_return_5d", "mean"),
    ).reset_index()


def global_spearman(signals: pd.DataFrame) -> float:
    from scipy.stats import spearmanr

    sub = signals[["probability_top_20pct", "excess_return_5d"]].dropna()
    if len(sub) < 3 or sub["probability_top_20pct"].nunique() < 2:
        return math.nan
    return float(spearmanr(sub["probability_top_20pct"], sub["excess_return_5d"]).correlation)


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


def year_sector_diagnostics(signals: pd.DataFrame, top_n: int = 20) -> tuple[pd.DataFrame, pd.DataFrame]:
    enriched = add_universe_metadata(signals)
    top = enriched[enriched["daily_rank"] <= top_n].copy()
    top["year"] = top["Date"].dt.year
    by_year = top.groupby("year").agg(
        count=("ticker", "count"),
        mean_future_return_5d=("future_return_5d", "mean"),
        win_rate=("future_return_5d", lambda s: float((s > 0).mean())),
        mean_excess_return_5d=("excess_return_5d", "mean"),
    ).reset_index()
    by_sector = top.groupby("sector").agg(
        count=("ticker", "count"),
        mean_future_return_5d=("future_return_5d", "mean"),
        win_rate=("future_return_5d", lambda s: float((s > 0).mean())),
        mean_excess_return_5d=("excess_return_5d", "mean"),
    ).reset_index().sort_values("count", ascending=False)
    return by_year, by_sector


def evaluate_signals(signals: pd.DataFrame, target_col: str = "target_top_20pct_5d") -> dict[str, Any]:
    from sklearn.metrics import average_precision_score, log_loss, precision_score, recall_score, roc_auc_score

    y = signals[target_col].astype(int)
    prob = signals["probability_top_20pct"].astype(float)
    pred_label = (prob >= 0.5).astype(int)
    topk = topk_analysis(signals)
    summary = signal_summary(signals)
    buy = summary[summary["final_signal"] == "BUY"]
    sell = summary[summary["final_signal"] == "SELL"]
    row20 = topk[topk["k"] == 20].iloc[0]
    return {
        "rows": int(len(signals)),
        "auc": float(roc_auc_score(y, prob)) if y.nunique() > 1 else math.nan,
        "logloss": float(log_loss(y, prob)),
        "average_precision": float(average_precision_score(y, prob)),
        "precision_top20": float(precision_score(y, pred_label, zero_division=0)),
        "recall_top20": float(recall_score(y, pred_label, zero_division=0)),
        "global_spearman": global_spearman(signals),
        "daily_spearman": daily_spearman(signals),
        "top20_mean_excess_return_5d": float(row20["mean_excess_return_5d"]),
        "top20_mean_future_return_5d": float(row20["mean_future_return_5d"]),
        "buy_count": int(buy["count"].iloc[0]) if len(buy) else 0,
        "buy_win_rate": float(buy["win_rate"].iloc[0]) if len(buy) else math.nan,
        "buy_mean_excess_return_5d": float(buy["mean_excess_return_5d"].iloc[0]) if len(buy) else math.nan,
        "sell_count": int(sell["count"].iloc[0]) if len(sell) else 0,
        "sell_negative_rate": float(sell["negative_rate"].iloc[0]) if len(sell) else math.nan,
        "sell_mean_excess_return_5d": float(sell["mean_excess_return_5d"].iloc[0]) if len(sell) else math.nan,
        "signal_distribution": signals["final_signal"].value_counts().to_dict(),
    }


def prepare_prediction_frame(df: pd.DataFrame, probability: np.ndarray) -> pd.DataFrame:
    cols = [
        "Date", "ticker", "Open", "Close", "target_top_20pct_5d", "future_return_5d",
        "excess_return_5d", "target_buy_hold_sell_5d", "return_20d", "momentum_20d",
        "return_20d_vs_spy", "return_20d_vs_sector", "vix_close", "pct_above_sma200",
        "close_spy",
    ]
    pred = df[[c for c in cols if c in df.columns]].copy()
    pred["probability_top_20pct"] = probability
    return pred


def save_candidate_outputs(name: str, signals: pd.DataFrame, metrics: dict[str, Any]) -> None:
    signals.to_parquet(SERIOUS_ROOT / "predictions" / "test" / f"{name}_test_predictions.parquet", index=False)
    write_json(metrics, SERIOUS_ROOT / "reports" / f"{name}_metrics.json")
    topk_analysis(signals).to_csv(SERIOUS_ROOT / "reports" / f"{name}_topk.csv", index=False)
    signal_summary(signals).to_csv(SERIOUS_ROOT / "reports" / f"{name}_signal_summary.csv", index=False)
    by_year, by_sector = year_sector_diagnostics(signals)
    by_year.to_csv(SERIOUS_ROOT / "reports" / f"{name}_by_year.csv", index=False)
    by_sector.to_csv(SERIOUS_ROOT / "reports" / f"{name}_by_sector.csv", index=False)


def copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)

