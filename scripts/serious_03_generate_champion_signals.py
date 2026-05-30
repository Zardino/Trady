#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from serious_model_utils import (
    BASELINE_ROOT,
    DATA_ROOT,
    SERIOUS_ROOT,
    add_universe_metadata,
    build_signals,
    clean_feature_frame,
    copy_file,
    ensure_serious_dirs,
    log_event,
    prepare_prediction_frame,
    read_split,
    write_json,
)


def main() -> int:
    ensure_serious_dirs()
    log_path = SERIOUS_ROOT / "logs" / "serious_03_generate_champion_signals.log"
    log_event("START champion forward signals", log_path)
    champion = json.loads((SERIOUS_ROOT / "models" / "champion" / "champion_metadata.json").read_text())
    if champion["source"] == "baseline_full":
        copy_file(BASELINE_ROOT / "predictions" / "full" / "forward_predictions.parquet", SERIOUS_ROOT / "predictions" / "forward" / "champion_forward_predictions.parquet")
        copy_file(BASELINE_ROOT / "signals" / "full" / "signal_history.parquet", SERIOUS_ROOT / "signals" / "forward" / "signal_history.parquet")
        copy_file(BASELINE_ROOT / "signals" / "full" / "latest_signals.csv", SERIOUS_ROOT / "signals" / "latest_signals.csv")
        copy_file(BASELINE_ROOT / "signals" / "full" / "latest_signals.parquet", SERIOUS_ROOT / "signals" / "latest_signals.parquet")
        signals = pd.read_parquet(SERIOUS_ROOT / "signals" / "forward" / "signal_history.parquet")
        latest = pd.read_csv(SERIOUS_ROOT / "signals" / "latest_signals.csv")
    else:
        from catboost import CatBoostClassifier

        features = json.loads((SERIOUS_ROOT / "models" / "champion" / "feature_columns.json").read_text())
        signal_config = json.loads((SERIOUS_ROOT / "config" / "serious_signal_config.json").read_text())
        forward = read_split("forward", features, ["return_20d", "momentum_20d", "return_20d_vs_spy"])
        model = CatBoostClassifier()
        model.load_model(SERIOUS_ROOT / "models" / "champion" / "classifier.cbm")
        prob = model.predict_proba(clean_feature_frame(forward, features))[:, 1]
        pred = prepare_prediction_frame(forward, prob)
        signals = add_universe_metadata(build_signals(pred, signal_config))
        signals.to_parquet(SERIOUS_ROOT / "predictions" / "forward" / "champion_forward_predictions.parquet", index=False)
        signals.to_parquet(SERIOUS_ROOT / "signals" / "forward" / "signal_history.parquet", index=False)
        latest_date = signals["Date"].max()
        latest = signals[signals["Date"] == latest_date].sort_values("daily_rank")
        latest.to_csv(SERIOUS_ROOT / "signals" / "latest_signals.csv", index=False)
        latest.to_parquet(SERIOUS_ROOT / "signals" / "latest_signals.parquet", index=False)
    latest_counts = latest["final_signal"].value_counts().to_dict()
    report = [
        "# Champion Signal Quality Report",
        "",
        f"Champion: {champion['champion_name']}",
        f"Latest date: {latest['Date'].iloc[0] if len(latest) else 'n/a'}",
        f"Latest tickers: {len(latest)}",
        f"Latest distribution: {latest_counts}",
        "",
        "## Top 20 BUY",
        latest.head(20).to_csv(index=False).strip(),
        "",
        "Forward was generated after champion selection and was not used for model selection.",
    ]
    (SERIOUS_ROOT / "reports" / "signal_quality_report.md").write_text("\n".join(report), encoding="utf-8")
    write_json({"latest_distribution": latest_counts, "forward_rows": int(len(signals))}, SERIOUS_ROOT / "reports" / "signal_quality_status.json")
    log_event(f"DONE champion signals latest_distribution={latest_counts}", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

