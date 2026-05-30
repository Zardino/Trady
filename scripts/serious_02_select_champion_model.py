#!/usr/bin/env python3
from __future__ import annotations

import json
import shutil

import pandas as pd

from serious_model_utils import BASELINE_ROOT, SERIOUS_ROOT, copy_file, ensure_serious_dirs, log_event, write_json


BASELINE = {
    "model_name": "FULL_MODEL_CLASSIFIER_full",
    "auc": 0.58535,
    "daily_spearman": 0.01309,
    "top20_mean_excess_return_5d": 0.00679,
    "buy_win_rate": 0.5283,
}


def main() -> int:
    ensure_serious_dirs()
    log_path = SERIOUS_ROOT / "logs" / "serious_02_select_champion_model.log"
    log_event("START champion selection", log_path)
    rows = []
    for path in sorted((SERIOUS_ROOT / "reports").glob("model_*_metrics.json")):
        data = json.loads(path.read_text())
        if data.get("status") == "skipped":
            continue
        rows.append(data)
    if not rows:
        raise SystemExit("No candidate metrics found")
    comp = pd.DataFrame(rows)
    comp["beats_top20_baseline"] = comp["top20_mean_excess_return_5d"] >= BASELINE["top20_mean_excess_return_5d"]
    comp["spearman_ok"] = comp["daily_spearman"] >= BASELINE["daily_spearman"] * 0.90
    comp["buy_wr_ok"] = comp["buy_win_rate"] > 0.52
    comp["selection_score"] = (
        comp["top20_mean_excess_return_5d"].fillna(-999) * 100
        + comp["daily_spearman"].fillna(-999) * 10
        + comp["buy_win_rate"].fillna(0)
    )
    comp = comp.sort_values("selection_score", ascending=False)
    best = comp.iloc[0].to_dict()
    use_baseline = not (
        bool(best.get("beats_top20_baseline"))
        and bool(best.get("spearman_ok"))
        and float(best.get("buy_win_rate", 0)) > 0.52
    )
    champion_dir = SERIOUS_ROOT / "models" / "champion"
    champion_dir.mkdir(parents=True, exist_ok=True)
    for old in champion_dir.glob("*"):
        if old.is_file():
            old.unlink()
    if use_baseline:
        champion = {
            "champion_name": "FULL_MODEL_CLASSIFIER_full",
            "source": "baseline_full",
            "reason": "No fast candidate beat the already validated full classifier on the required champion criteria.",
            **BASELINE,
        }
        for name in ["classifier.cbm", "feature_columns.json", "model_metadata.json", "training_config.json", "validation_metrics.json", "test_metrics.json", "feature_importance.csv"]:
            src = BASELINE_ROOT / "models" / "full" / name
            if src.exists():
                copy_file(src, champion_dir / name)
        copy_file(BASELINE_ROOT / "predictions" / "full" / "test_predictions.parquet", SERIOUS_ROOT / "predictions" / "test" / "champion_test_predictions.parquet")
    else:
        model_name = str(best["model_name"])
        champion = {"champion_name": model_name, "source": "candidate_fast", "reason": "Best candidate met or exceeded baseline criteria.", **best}
        src_dir = SERIOUS_ROOT / "models" / "candidates" / model_name
        if src_dir.exists():
            for src in src_dir.glob("*"):
                if src.is_file():
                    shutil.copy2(src, champion_dir / src.name)
        copy_file(SERIOUS_ROOT / "predictions" / "test" / f"{model_name}_test_predictions.parquet", SERIOUS_ROOT / "predictions" / "test" / "champion_test_predictions.parquet")
    write_json(champion, champion_dir / "champion_metadata.json")
    comp_with_baseline = pd.concat([comp, pd.DataFrame([{**BASELINE, "model_type": "baseline_full", "selection_score": None}])], ignore_index=True)
    comp_with_baseline.to_csv(SERIOUS_ROOT / "reports" / "model_comparison.csv", index=False)
    report = [
        "# Champion Model Selection",
        "",
        f"Champion: {champion['champion_name']}",
        f"Source: {champion['source']}",
        f"Reason: {champion['reason']}",
        "",
        "## Comparison",
        "```csv",
        comp_with_baseline.to_csv(index=False).strip(),
        "```",
    ]
    (SERIOUS_ROOT / "reports" / "model_comparison.md").write_text("\n".join(report), encoding="utf-8")
    (SERIOUS_ROOT / "reports" / "champion_model_report.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE champion={champion['champion_name']} source={champion['source']}", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

