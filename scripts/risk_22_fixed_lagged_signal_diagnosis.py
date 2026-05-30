#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from risk_phase5_2_utils import PHASE5_2_ROOT, config, ensure_dirs, load_context, log, official_champion, save_chart, save_variant, simulate_variant, write_json


def top_sets(signals: pd.DataFrame, top_n: int) -> dict:
    return {d: set(g.sort_values(["daily_rank", "ticker"]).head(top_n)["ticker"]) for d, g in signals.groupby("Date", sort=True)}


def main() -> int:
    ensure_dirs()
    log("START fixed lagged signal diagnosis", "risk_22_fixed_lagged_signal_diagnosis.log")
    cfg = config()
    ctx = load_context(cfg)
    _, _, _, champ = official_champion()
    official_return = float(champ["total_return"])
    top_n = int(cfg["top_n"])
    sets = top_sets(ctx.signals, top_n)
    dates = sorted(sets)
    overlap_rows = []
    for lag in cfg["lags_to_test"]:
        vals = []
        for i in range(lag, len(dates)):
            vals.append(len(sets[dates[i]] & sets[dates[i - lag]]))
        overlap_rows.append({
            "lag": lag,
            "average_overlap_count": float(pd.Series(vals).mean()) if vals else 0.0,
            "average_overlap_percentage": float(pd.Series(vals).mean() / top_n) if vals else 0.0,
            "median_overlap": float(pd.Series(vals).median()) if vals else 0.0,
            "min_overlap": int(min(vals)) if vals else 0,
            "max_overlap": int(max(vals)) if vals else 0,
        })
    overlap = pd.DataFrame(overlap_rows)
    overlap.to_csv(PHASE5_2_ROOT / "tables" / "fixed_lagged_signal_overlap.csv", index=False)
    rows = []
    for lag in cfg["lags_to_test"]:
        name = f"LAGGED_{lag}D_WITH_REGIME"
        eq, tr, pos, m = simulate_variant(ctx, name, "lagged", regime=True, selection_mode="topn", lag=int(lag), seed=100 + int(lag))
        m["percentage_of_official_champion_return"] = float(m["total_return"] / official_return)
        save_variant(name, eq, tr, pos, m)
        rows.append(m)
    metrics = pd.DataFrame(rows)
    metrics.to_csv(PHASE5_2_ROOT / "tables" / "fixed_lagged_signal_metrics.csv", index=False)
    lag1_capture = float(metrics.loc[metrics["variant"] == "LAGGED_1D_WITH_REGIME", "percentage_of_official_champion_return"].iloc[0])
    lag1_overlap = float(overlap.loc[overlap["lag"] == 1, "average_overlap_percentage"].iloc[0])
    lag5_capture = float(metrics.loc[metrics["variant"] == "LAGGED_5D_WITH_REGIME", "percentage_of_official_champion_return"].iloc[0]) if (metrics["variant"] == "LAGGED_5D_WITH_REGIME").any() else 0.0
    if lag1_capture > 0.90 and lag1_overlap > 0.75 and lag5_capture > 0.75:
        interpretation = "REBALANCE_REDUNDANT"
    elif lag1_capture > 0.90 and lag1_overlap > 0.75:
        interpretation = "HEALTHY_PERSISTENT_SIGNAL"
    elif lag1_capture > 0.90:
        interpretation = "SUSPICIOUS_STRUCTURE"
    else:
        interpretation = "INCONCLUSIVE"
    audit = {"interpretation": interpretation, "lag1_capture": lag1_capture, "lag1_overlap_pct": lag1_overlap, "lag5_capture": lag5_capture}
    write_json(audit, PHASE5_2_ROOT / "audit" / "fixed_lagged_signal_diagnosis.json")
    save_chart(overlap, "lag", ["average_overlap_percentage"], PHASE5_2_ROOT / "charts" / "fixed_top20_overlap_by_lag.png", "Fixed top20 overlap by lag")
    report = [
        "# Fixed Lagged Signal Diagnosis",
        "",
        f"Interpretation: {interpretation}",
        f"Lag 1 capture: {lag1_capture:.2%}",
        f"Lag 1 overlap: {lag1_overlap:.2%}",
        f"Lag 5 capture: {lag5_capture:.2%}",
        "",
        "```csv",
        metrics.to_csv(index=False).strip(),
        "```",
    ]
    (PHASE5_2_ROOT / "reports" / "fixed_lagged_signal_diagnosis.md").write_text("\n".join(report), encoding="utf-8")
    log(f"DONE fixed lagged signal diagnosis {interpretation}", "risk_22_fixed_lagged_signal_diagnosis.log")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
