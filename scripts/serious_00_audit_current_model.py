#!/usr/bin/env python3
from __future__ import annotations

import json
import shutil

import pandas as pd

from serious_model_utils import BASELINE_ROOT, DATA_ROOT, SERIOUS_ROOT, add_universe_metadata, ensure_serious_dirs, log_event, year_sector_diagnostics


def main() -> int:
    ensure_serious_dirs()
    for name in ["serious_training_config.json", "serious_signal_config.json", "backtest_config.json", "paper_trading_readiness_config.json"]:
        src = SERIOUS_ROOT.parent / "config" / name
        if src.exists():
            shutil.copy2(src, SERIOUS_ROOT / "config" / name)
    log_path = SERIOUS_ROOT / "logs" / "serious_00_audit_current_model.log"
    log_event("START current model audit", log_path)

    metrics = json.loads((BASELINE_ROOT / "models" / "full" / "test_metrics.json").read_text())
    topk = pd.read_csv(BASELINE_ROOT / "reports" / "full" / "topk_test_analysis.csv")
    predictions = pd.read_parquet(BASELINE_ROOT / "predictions" / "full" / "test_predictions.parquet")
    predictions = add_universe_metadata(predictions)
    latest = pd.read_csv(BASELINE_ROOT / "signals" / "full" / "latest_signals.csv")
    features = json.loads((DATA_ROOT / "features" / "feature_columns.json").read_text())

    by_year, by_sector = year_sector_diagnostics(predictions)
    diagnostics = []
    for _, row in topk.iterrows():
        diagnostics.append({"section": "topk", "bucket": f"k={int(row['k'])}", **row.to_dict()})
    for _, row in by_year.iterrows():
        diagnostics.append({"section": "top20_by_year", "bucket": int(row["year"]), **row.to_dict()})
    for _, row in by_sector.iterrows():
        diagnostics.append({"section": "top20_by_sector", "bucket": row["sector"], **row.to_dict()})
    diag = pd.DataFrame(diagnostics)
    diag.to_csv(SERIOUS_ROOT / "reports" / "current_model_diagnostics.csv", index=False)

    sector_counts = predictions[predictions["daily_rank"] <= 20]["sector"].value_counts(normalize=True).head(10)
    signal_counts = predictions["final_signal"].value_counts()
    importance_path = BASELINE_ROOT / "models" / "full" / "feature_importance.csv"
    importance_text = ""
    if importance_path.exists():
        imp = pd.read_csv(importance_path).head(15)
        importance_text = imp.to_csv(index=False).strip()
    report = [
        "# Current Full Classifier Audit",
        "",
        "Baseline: FULL_MODEL_CLASSIFIER/full.",
        "",
        "## Metrics",
        "```json",
        json.dumps(metrics, indent=2, sort_keys=True),
        "```",
        "",
        "## Top-K",
        "```csv",
        topk.to_csv(index=False).strip(),
        "```",
        "",
        "## Signal Distribution",
        signal_counts.to_json(),
        "",
        "## Top20 Sector Concentration",
        sector_counts.to_json(),
        "",
        "## Latest Top 20 BUY",
        latest.head(20).to_csv(index=False).strip(),
        "",
        "## Top Feature Importance",
        "```csv",
        importance_text,
        "```",
        "",
        f"Feature count from FULL_DATASET: {len(features)}",
        "",
        "## Warnings",
        "- survivorship_bias: current S&P 500 constituents only",
    ]
    (SERIOUS_ROOT / "reports" / "current_model_audit.md").write_text("\n".join(report), encoding="utf-8")
    log_event("DONE current model audit", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

