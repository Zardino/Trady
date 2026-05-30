#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from test10_config import TEST_ROOT


def main() -> int:
    argparse.ArgumentParser().parse_args()
    issues = []
    warnings = []
    required = [
        TEST_ROOT / "processed" / "combined_equity_prices.parquet",
        TEST_ROOT / "features" / "feature_dataset.parquet",
        TEST_ROOT / "features" / "feature_columns.json",
        TEST_ROOT / "targets" / "targets.parquet",
        TEST_ROOT / "ml_ready" / "train.parquet",
        TEST_ROOT / "ml_ready" / "validation.parquet",
        TEST_ROOT / "ml_ready" / "test.parquet",
        TEST_ROOT / "ml_ready" / "forward.parquet",
    ]
    for path in required:
        if not path.exists():
            issues.append(f"missing {path}")
    feature_cols = []
    if (TEST_ROOT / "features" / "feature_columns.json").exists():
        feature_cols = json.loads((TEST_ROOT / "features" / "feature_columns.json").read_text(encoding="utf-8"))
        forbidden = [c for c in feature_cols if c.startswith("future_return") or c.startswith("target_")]
        if forbidden:
            issues.append(f"leakage columns in feature_columns: {forbidden}")
    split_rows = {}
    split_ranges = {}
    target_dist = {}
    for name in ["train", "validation", "test", "forward"]:
        path = TEST_ROOT / "ml_ready" / f"{name}.parquet"
        if not path.exists():
            continue
        df = pd.read_parquet(path)
        split_rows[name] = int(len(df))
        if not df.empty:
            df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
            split_ranges[name] = [df["Date"].min().date().isoformat(), df["Date"].max().date().isoformat()]
            if "target_buy_hold_sell_5d" in df.columns:
                counts = df["target_buy_hold_sell_5d"].astype("string").fillna("NA").value_counts(dropna=False)
                target_dist[name] = {str(k): int(v) for k, v in counts.items()}
            numeric = df.select_dtypes(include=[np.number])
            if len(numeric.columns):
                nan_ratio = float(numeric.isna().mean().mean())
                if nan_ratio > 0.35:
                    warnings.append(f"{name} high mean nan ratio {nan_ratio:.3f}")
                if np.isinf(numeric.to_numpy(dtype=float, na_value=np.nan)).any():
                    issues.append(f"{name} contains infinite values")
        else:
            warnings.append(f"{name} empty")
    status = "FAILED" if issues else ("WARNING" if warnings else "PASS")
    lines = [
        "# Final TEST_10_TICKER Health Check",
        "",
        f"Status: {status}",
        "",
        "## Split Rows",
        json.dumps(split_rows, indent=2),
        "",
        "## Split Ranges",
        json.dumps(split_ranges, indent=2),
        "",
        "## Target Distribution",
        json.dumps(target_dist, indent=2),
        "",
        "## Issues",
        "\n".join(f"- {x}" for x in issues) if issues else "- none",
        "",
        "## Warnings",
        "\n".join(f"- {x}" for x in warnings) if warnings else "- none",
        "",
        "Leakage check: " + ("FAILED" if any("leakage" in x for x in issues) else "PASS"),
    ]
    (TEST_ROOT / "reports" / "final_test_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(status)
    return 1 if status == "FAILED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
