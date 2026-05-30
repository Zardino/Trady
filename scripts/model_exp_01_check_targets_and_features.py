#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "FULL_MODEL_EXPERIMENTS"
DATA = ROOT / "FULL_DATASET"


def ensure_dirs() -> None:
    (EXP / "reports").mkdir(parents=True, exist_ok=True)


def add_sector(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "sector" in df.columns:
        df = df.drop(columns=["sector"])
    uni_path = DATA / "universe" / "sp500_current_constituents.csv"
    if not uni_path.exists():
        df["sector"] = "UNKNOWN"
        return df
    uni = pd.read_csv(uni_path)
    meta = uni[["ticker_yfinance", "sector"]].rename(columns={"ticker_yfinance": "ticker"}).drop_duplicates("ticker")
    out = df.merge(meta, on="ticker", how="left")
    out["sector"] = out["sector"].fillna("UNKNOWN")
    return out


def read_split(name: str, columns: list[str]) -> pd.DataFrame:
    df = pd.read_parquet(DATA / "ml_ready" / f"{name}.parquet", columns=columns)
    df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
    df["split"] = name
    df["year"] = df["Date"].dt.year
    return add_sector(df)


def main() -> int:
    ensure_dirs()
    feature_columns = json.loads((DATA / "features" / "feature_columns.json").read_text())
    base_cols = ["Date", "ticker", "excess_return_5d", "daily_excess_rank_pct_5d", "target_top_20pct_5d", "target_buy_hold_sell_5d"]
    train = read_split("train", list(dict.fromkeys(base_cols + feature_columns)))
    validation = read_split("validation", list(dict.fromkeys(base_cols + feature_columns)))
    test = read_split("test", list(dict.fromkeys(base_cols + feature_columns)))
    all_df = pd.concat([train, validation, test], ignore_index=True)

    target_year = all_df.groupby(["split", "year"]).agg(
        rows=("ticker", "count"),
        tickers=("ticker", "nunique"),
        excess_mean=("excess_return_5d", "mean"),
        excess_std=("excess_return_5d", "std"),
        top20_rate=("target_top_20pct_5d", "mean"),
        buy_rate=("target_buy_hold_sell_5d", lambda s: float((s == "BUY").mean())),
        sell_rate=("target_buy_hold_sell_5d", lambda s: float((s == "SELL").mean())),
    ).reset_index()
    target_sector = all_df.groupby(["split", "sector"]).agg(
        rows=("ticker", "count"),
        excess_mean=("excess_return_5d", "mean"),
        excess_std=("excess_return_5d", "std"),
        top20_rate=("target_top_20pct_5d", "mean"),
        buy_rate=("target_buy_hold_sell_5d", lambda s: float((s == "BUY").mean())),
        sell_rate=("target_buy_hold_sell_5d", lambda s: float((s == "SELL").mean())),
    ).reset_index()

    daily_counts = all_df.groupby(["split", "Date"]).agg(
        ticker_count=("ticker", "nunique"),
        top20_rate=("target_top_20pct_5d", "mean"),
    ).reset_index()
    few_ticker_days = daily_counts[daily_counts["ticker_count"] < 50]
    top20_deviation = daily_counts.assign(dev=(daily_counts["top20_rate"] - 0.20).abs())["dev"].describe()

    feature_nan_rows = []
    for split, df in [("train", train), ("validation", validation), ("test", test)]:
        x = df[feature_columns].replace([np.inf, -np.inf], np.nan)
        for col in feature_columns:
            feature_nan_rows.append({
                "split": split,
                "feature": col,
                "nan_ratio": float(x[col].isna().mean()),
                "nunique": int(x[col].nunique(dropna=True)),
                "std": float(pd.to_numeric(x[col], errors="coerce").std()),
            })
    nan_report = pd.DataFrame(feature_nan_rows)

    sample = train[feature_columns].replace([np.inf, -np.inf], np.nan).sample(min(200000, len(train)), random_state=42)
    corr = sample.corr(numeric_only=True).abs()
    pairs = []
    cols = corr.columns.tolist()
    for i, c1 in enumerate(cols):
        for c2 in cols[i + 1:]:
            val = corr.loc[c1, c2]
            if pd.notna(val) and val >= 0.95:
                pairs.append({"feature_1": c1, "feature_2": c2, "abs_corr": float(val)})
    corr_report = pd.DataFrame(pairs).sort_values("abs_corr", ascending=False)

    target_year.to_csv(EXP / "reports" / "target_distribution_by_year.csv", index=False)
    target_sector.to_csv(EXP / "reports" / "target_distribution_by_sector.csv", index=False)
    nan_report.to_csv(EXP / "reports" / "feature_nan_report.csv", index=False)
    corr_report.to_csv(EXP / "reports" / "feature_correlation_report.csv", index=False)

    constant = nan_report[nan_report["nunique"] <= 1]["feature"].drop_duplicates().tolist()
    high_nan = nan_report[nan_report["nan_ratio"] > 0.35][["split", "feature", "nan_ratio"]]
    report = [
        "# Target and Feature Diagnosis",
        "",
        "## Target Distribution By Split",
        all_df.groupby("split").agg(
            rows=("ticker", "count"),
            excess_mean=("excess_return_5d", "mean"),
            excess_std=("excess_return_5d", "std"),
            top20_rate=("target_top_20pct_5d", "mean"),
        ).reset_index().to_csv(index=False).strip(),
        "",
        "## Daily Top20 Quality",
        f"- top20 daily absolute deviation from 20%: `{top20_deviation.to_dict()}`",
        f"- days with fewer than 50 tickers: {len(few_ticker_days)}",
        "",
        "## Feature Issues",
        f"- constant features: {constant}",
        f"- high NaN rows: {len(high_nan)}",
        f"- highly correlated pairs >=0.95: {len(corr_report)}",
        "",
        "## Notes",
        "- Train/validation/test target distributions differ by market regime; this is expected but relevant.",
        "- Correlated technical features are numerous and can dilute tree-model importance.",
        "- No forward data is used here.",
    ]
    (EXP / "reports" / "target_feature_diagnosis.md").write_text("\n".join(report), encoding="utf-8")
    print("target/feature diagnosis written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
