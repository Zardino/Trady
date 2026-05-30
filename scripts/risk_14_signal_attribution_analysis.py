#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from risk_phase5_utils import PHASE5_ROOT, config, ensure_phase5_dirs, load_context, log_event, save_chart, save_outputs, simulate_variant, write_json


def main() -> int:
    ensure_phase5_dirs()
    log_event("START signal attribution", "risk_14_signal_attribution_analysis.log")
    cfg = config()
    ctx = load_context(cfg)
    variants = [
        ("champion_full", "champion", "ma100_ma200", "topn", 1),
        ("ml_ranking_no_regime", "champion", "none", "topn", 2),
        ("regime_filter_equal_weight", "random", "ma100_ma200", "all", 3),
        ("equal_weight_with_regime_filter", "random", "ma100_ma200", "all", 4),
        ("random_top20_with_regime", "random", "ma100_ma200", "topn", 5),
        ("previous_day_top20_persistence", "previous_day", "ma100_ma200", "topn", 6),
        ("sector_neutral_random", "sector_random", "ma100_ma200", "topn", 7),
    ]
    rows = []
    curves = {}
    champion_period = None
    for name, rank, regime, selection, seed in variants:
        eq, tr, pos, m = simulate_variant(ctx, name, rank, regime, selection, seed=seed)
        save_outputs(name, eq, tr, pos, m)
        rows.append(m)
        curves[name] = eq[["Date", "period_return", "equity"]].copy()
        if name == "champion_full":
            champion_period = eq["period_return"].reset_index(drop=True)
    df = pd.DataFrame(rows)
    champ = df[df["variant"] == "champion_full"].iloc[0]
    rand = df[df["variant"] == "random_top20_with_regime"].iloc[0]
    regime = df[df["variant"] == "regime_filter_equal_weight"].iloc[0]
    ml_no = df[df["variant"] == "ml_ranking_no_regime"].iloc[0]
    prev = df[df["variant"] == "previous_day_top20_persistence"].iloc[0]
    scores = {
        "model_contribution_score": float((champ["total_return"] - rand["total_return"]) / max(abs(champ["total_return"]), 1e-9)),
        "regime_contribution_score": float((champ["total_return"] - ml_no["total_return"]) / max(abs(champ["total_return"]), 1e-9)),
        "persistence_contribution_score": float(prev["total_return"] / max(abs(champ["total_return"]), 1e-9)),
        "random_baseline_gap": float(champ["total_return"] - rand["total_return"]),
    }
    correlations = []
    for name, curve in curves.items():
        if champion_period is not None and len(curve) == len(champion_period):
            correlations.append({"variant": name, "correlation_with_champion": float(curve["period_return"].reset_index(drop=True).corr(champion_period))})
    corr = pd.DataFrame(correlations)
    df = df.merge(corr, on="variant", how="left")
    df["capture_ratio_vs_champion"] = df["total_return"] / float(champ["total_return"])
    df.to_csv(PHASE5_ROOT / "tables" / "signal_attribution_metrics.csv", index=False)
    write_json(scores, PHASE5_ROOT / "audit" / "signal_attribution_scores.json")
    chart = df[["variant", "total_return", "sharpe", "max_drawdown"]].copy()
    save_chart(chart.reset_index().rename(columns={"index": "idx"}), "idx", ["total_return", "sharpe", "max_drawdown"], PHASE5_ROOT / "charts" / "signal_attribution_comparison.png", "Signal attribution comparison")
    report = ["# Signal Attribution Report", "", json.dumps(scores, indent=2), "", "```csv", df.to_csv(index=False).strip(), "```"]
    (PHASE5_ROOT / "reports" / "signal_attribution_report.md").write_text("\n".join(report), encoding="utf-8")
    log_event("DONE signal attribution", "risk_14_signal_attribution_analysis.log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
