#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from model_signal_builder import topk_analysis

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "FULL_MODEL_EXPERIMENTS"
DATA = ROOT / "FULL_DATASET"
MODEL = ROOT / "FULL_MODEL"


def ensure_dirs() -> None:
    (EXP / "reports").mkdir(parents=True, exist_ok=True)


def add_sector(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "sector" in df.columns:
        df = df.drop(columns=["sector"])
    uni = pd.read_csv(DATA / "universe" / "sp500_current_constituents.csv")
    meta = uni[["ticker_yfinance", "sector"]].rename(columns={"ticker_yfinance": "ticker"}).drop_duplicates("ticker")
    out = df.merge(meta, on="ticker", how="left")
    out["sector"] = out["sector"].fillna("UNKNOWN")
    return out


def make_rank_frame(df: pd.DataFrame, score_col: str, baseline: str) -> pd.DataFrame:
    out = df.copy()
    out["predicted_excess_return_5d"] = pd.to_numeric(out[score_col], errors="coerce")
    pieces = []
    for _, g in out.groupby("Date", sort=True):
        g = g.sort_values(["predicted_excess_return_5d", "ticker"], ascending=[False, True]).copy()
        g["daily_rank"] = np.arange(1, len(g) + 1)
        pieces.append(g)
    out = pd.concat(pieces, ignore_index=True)
    out["baseline"] = baseline
    return out


def summarize_by_year_and_sector(ranked: pd.DataFrame, baseline: str) -> pd.DataFrame:
    top20 = ranked[ranked["daily_rank"] <= 20].copy()
    top20["year"] = top20["Date"].dt.year
    a = top20.groupby("year").agg(
        mean_excess_return_5d=("excess_return_5d", "mean"),
        mean_future_return_5d=("future_return_5d", "mean"),
        win_rate=("future_return_5d", lambda s: float((s > 0).mean())),
        count=("ticker", "count"),
    ).reset_index()
    a["baseline"] = baseline
    a["group_type"] = "year"
    a = a.rename(columns={"year": "group"})
    b = top20.groupby("sector").agg(
        mean_excess_return_5d=("excess_return_5d", "mean"),
        mean_future_return_5d=("future_return_5d", "mean"),
        win_rate=("future_return_5d", lambda s: float((s > 0).mean())),
        count=("ticker", "count"),
    ).reset_index()
    b["baseline"] = baseline
    b["group_type"] = "sector"
    b = b.rename(columns={"sector": "group"})
    return pd.concat([a, b], ignore_index=True)


def main() -> int:
    ensure_dirs()
    cols = [
        "Date", "ticker", "future_return_5d", "excess_return_5d", "return_20d", "return_50d",
        "return_5d", "volatility_20d", "return_20d_vs_spy", "return_20d_vs_sector",
    ]
    test = pd.read_parquet(DATA / "ml_ready" / "test.parquet", columns=cols)
    test["Date"] = pd.to_datetime(test["Date"]).dt.tz_localize(None)
    test = add_sector(test)
    fast = pd.read_parquet(MODEL / "predictions" / "fast" / "test_predictions.parquet")
    fast = fast[["Date", "ticker", "predicted_excess_return_5d", "probability_top_20pct"]]
    fast["Date"] = pd.to_datetime(fast["Date"]).dt.tz_localize(None)
    test = test.merge(fast, on=["Date", "ticker"], how="left")
    rng = np.random.default_rng(42)
    test["random_score"] = rng.normal(size=len(test))
    test["inverse_volatility_20d"] = -pd.to_numeric(test["volatility_20d"], errors="coerce")

    baselines = {
        "random_daily_selection": "random_score",
        "momentum_20d": "return_20d",
        "momentum_50d": "return_50d",
        "return_20d": "return_20d",
        "return_5d": "return_5d",
        "volatility_20d_inverse": "inverse_volatility_20d",
        "return_20d_vs_spy": "return_20d_vs_spy",
        "return_20d_vs_sector": "return_20d_vs_sector",
        "fast_classifier_probability_top20": "probability_top_20pct",
        "fast_predicted_excess_return_5d": "predicted_excess_return_5d",
    }
    rows = []
    stability = []
    for name, score in baselines.items():
        ranked = make_rank_frame(test, score, name)
        tk = topk_analysis(ranked, [5, 10, 20, 50])
        tk["baseline"] = name
        rows.append(tk)
        stability.append(summarize_by_year_and_sector(ranked, name))
    comparison = pd.concat(rows, ignore_index=True)
    comparison = comparison[["baseline", "k", "count", "mean_future_return_5d", "median_future_return_5d", "win_rate", "mean_excess_return_5d", "mean_daily_top_minus_universe"]]
    comparison.to_csv(EXP / "reports" / "baseline_comparison.csv", index=False)
    pd.concat(stability, ignore_index=True).to_csv(EXP / "reports" / "baseline_stability.csv", index=False)
    best = comparison[comparison["k"] == 20].sort_values("mean_excess_return_5d", ascending=False).head(5)
    report = [
        "# Baseline Comparison",
        "",
        "## Best Baselines By Top20 Mean Excess",
        best.to_csv(index=False).strip(),
        "",
        "## Full Table",
        comparison.to_csv(index=False).strip(),
    ]
    (EXP / "reports" / "baseline_comparison.md").write_text("\n".join(report), encoding="utf-8")
    print("baseline comparison written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
