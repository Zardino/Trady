#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "FULL_MODEL_EXPERIMENTS"
FULL_MODEL = ROOT / "FULL_MODEL"
DATA = ROOT / "FULL_DATASET"


def ensure_dirs() -> None:
    for p in [EXP / "reports", EXP / "logs"]:
        p.mkdir(parents=True, exist_ok=True)


def add_sector(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "sector" in df.columns:
        df = df.drop(columns=["sector"])
    path = DATA / "universe" / "sp500_current_constituents.csv"
    if not path.exists():
        df["sector"] = "UNKNOWN"
        return df
    uni = pd.read_csv(path)
    meta = uni[["ticker_yfinance", "sector"]].rename(columns={"ticker_yfinance": "ticker"}).drop_duplicates("ticker")
    out = df.merge(meta, on="ticker", how="left")
    out["sector"] = out["sector"].fillna("UNKNOWN")
    return out


def safe_spearman(g: pd.DataFrame) -> float:
    sub = g[["excess_return_5d", "predicted_excess_return_5d"]].dropna()
    if len(sub) < 3 or sub["predicted_excess_return_5d"].nunique() < 2:
        return np.nan
    return float(spearmanr(sub["excess_return_5d"], sub["predicted_excess_return_5d"]).correlation)


def describe_series(s: pd.Series) -> dict:
    return {
        "mean": float(s.mean()),
        "std": float(s.std()),
        "min": float(s.min()),
        "p01": float(s.quantile(0.01)),
        "p05": float(s.quantile(0.05)),
        "p50": float(s.quantile(0.50)),
        "p95": float(s.quantile(0.95)),
        "p99": float(s.quantile(0.99)),
        "max": float(s.max()),
        "nunique": int(s.nunique(dropna=True)),
    }


def main() -> int:
    ensure_dirs()
    pred_path = FULL_MODEL / "predictions" / "fast" / "test_predictions.parquet"
    df = pd.read_parquet(pred_path)
    df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
    df["year"] = df["Date"].dt.year
    df = add_sector(df)

    daily = df.groupby("Date", sort=True).apply(safe_spearman, include_groups=False).rename("daily_spearman").reset_index()
    daily["year"] = pd.to_datetime(daily["Date"]).dt.year
    daily_analysis = daily.groupby("year").agg(
        mean_daily_spearman=("daily_spearman", "mean"),
        median_daily_spearman=("daily_spearman", "median"),
        positive_days=("daily_spearman", lambda s: int((s > 0).sum())),
        days=("daily_spearman", "count"),
    ).reset_index()

    by_year = df.groupby("year").apply(safe_spearman, include_groups=False).rename("spearman").reset_index()
    buy_year = df[df["final_signal"] == "BUY"].groupby("year").agg(
        buy_count=("ticker", "count"),
        buy_mean_excess=("excess_return_5d", "mean"),
        buy_mean_future=("future_return_5d", "mean"),
        buy_win_rate=("future_return_5d", lambda s: float((s > 0).mean())),
    ).reset_index()
    by_sector = df.groupby("sector").apply(safe_spearman, include_groups=False).rename("spearman").reset_index()
    buy_sector = df[df["final_signal"] == "BUY"].groupby("sector").agg(
        buy_count=("ticker", "count"),
        buy_mean_excess=("excess_return_5d", "mean"),
        buy_mean_future=("future_return_5d", "mean"),
        buy_win_rate=("future_return_5d", lambda s: float((s > 0).mean())),
    ).reset_index().sort_values("buy_count", ascending=False)
    sell_summary = df[df["final_signal"] == "SELL"].agg(
        sell_count=("ticker", "count"),
        sell_mean_excess=("excess_return_5d", "mean"),
        sell_mean_future=("future_return_5d", "mean"),
        sell_negative_rate=("future_return_5d", lambda s: float((s < 0).mean())),
    )
    pred_desc = describe_series(df["predicted_excess_return_5d"])
    prob_desc = describe_series(df["probability_top_20pct"]) if "probability_top_20pct" in df else {}
    compression_ratio = pred_desc["std"] / float(df["excess_return_5d"].std())
    latest = pd.read_csv(FULL_MODEL / "signals" / "fast" / "latest_signals.csv")
    latest = add_sector(latest)
    latest_sector = latest.groupby(["sector", "final_signal"]).size().unstack(fill_value=0).reset_index()

    daily_analysis.to_csv(EXP / "reports" / "fast_existing_daily_analysis.csv", index=False)
    sections = [
        "# Fast Existing Diagnosis",
        "",
        "## Test Metrics",
        "```json",
        json.dumps(json.loads((FULL_MODEL / "models" / "fast" / "test_metrics.json").read_text()), indent=2),
        "```",
        "",
        "## Spearman Per Year",
        by_year.to_csv(index=False).strip(),
        "",
        "## BUY Per Year",
        buy_year.to_csv(index=False).strip(),
        "",
        "## Spearman Per Sector",
        by_sector.sort_values("spearman").to_csv(index=False).strip(),
        "",
        "## BUY Per Sector",
        buy_sector.to_csv(index=False).strip(),
        "",
        "## Prediction Compression",
        f"- predicted std / target std: {compression_ratio:.6f}",
        f"- predicted distribution: `{pred_desc}`",
        f"- probability distribution: `{prob_desc}`",
        "",
        "## Latest Sector Concentration",
        latest_sector.to_csv(index=False).strip(),
        "",
        "## SELL Summary",
        sell_summary.to_string(),
        "",
        "## Diagnosis",
        "- Il fast attuale produce segnale tecnicamente valido ma predizioni compresse.",
        "- Daily Spearman test negativo: il ranking giornaliero non e' robusto.",
        "- SELL non deve essere interpretato come short: qui serve solo come debolezza relativa.",
    ]
    (EXP / "reports" / "fast_existing_diagnosis.md").write_text("\n".join(sections), encoding="utf-8")
    print("fast diagnosis written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
