#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import date

import pandas as pd

from test10_config import TEST_ROOT
from ticker_download_utils import atomic_write_parquet


SPLITS = {
    "train": ("2000-01-01", "2018-12-31"),
    "validation": ("2019-01-01", "2021-12-31"),
    "test": ("2022-01-01", "2024-12-31"),
    "forward": ("2025-01-01", date.today().isoformat()),
}


def main() -> int:
    argparse.ArgumentParser().parse_args()
    features = pd.read_parquet(TEST_ROOT / "features" / "feature_dataset.parquet")
    targets = pd.read_parquet(TEST_ROOT / "targets" / "targets.parquet")
    features["Date"] = pd.to_datetime(features["Date"]).dt.tz_localize(None)
    targets["Date"] = pd.to_datetime(targets["Date"]).dt.tz_localize(None)
    data = features.merge(targets, on=["Date", "ticker"], how="left")
    report = {}
    for name, (start, end) in SPLITS.items():
        mask = (data["Date"] >= pd.Timestamp(start)) & (data["Date"] <= pd.Timestamp(end))
        part = data.loc[mask].copy()
        if name != "forward" and "target_buy_hold_sell_5d" in part.columns:
            part = part[part["target_buy_hold_sell_5d"].notna()].copy()
        atomic_write_parquet(part, TEST_ROOT / "ml_ready" / f"{name}.parquet")
        report[name] = {
            "start": start,
            "end": end,
            "rows": int(len(part)),
            "tickers": int(part["ticker"].nunique()) if not part.empty else 0,
            "first_date": part["Date"].min().date().isoformat() if not part.empty else "",
            "last_date": part["Date"].max().date().isoformat() if not part.empty else "",
        }
    metadata = {"splits": report, "created_for": "TEST_10_TICKER", "note": "No model training or backtest executed."}
    (TEST_ROOT / "ml_ready" / "dataset_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (TEST_ROOT / "reports" / "split_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("splits " + " ".join(f"{k}={v['rows']}" for k, v in report.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
