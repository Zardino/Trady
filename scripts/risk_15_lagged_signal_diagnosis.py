#!/usr/bin/env python3
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from risk_phase5_utils import PHASE5_ROOT, config, ensure_phase5_dirs, load_context, log_event, save_chart, simulate_variant, write_json


def top_set_by_date(signals: pd.DataFrame, lag: int) -> pd.DataFrame:
    top = signals[signals["daily_rank"] <= 20][["Date", "ticker"]].copy()
    top["Date"] = pd.to_datetime(top["Date"])
    dates = sorted(top["Date"].unique())
    rows = []
    for i in range(lag, len(dates)):
        cur = set(top[top["Date"] == dates[i]]["ticker"])
        prev = set(top[top["Date"] == dates[i - lag]]["ticker"])
        overlap = len(cur & prev)
        rows.append({"lag": lag, "Date": dates[i], "overlap_count": overlap, "overlap_pct": overlap / 20.0, "implied_turnover": 1.0 - overlap / 20.0})
    return pd.DataFrame(rows)


def main() -> int:
    ensure_phase5_dirs()
    log_event("START lagged signal diagnosis", "risk_15_lagged_signal_diagnosis.log")
    cfg = config()
    ctx = load_context(cfg)
    signals = ctx.signals.sort_values(["ticker", "Date"]).copy()
    lags = cfg["lags_to_test"]
    overlap = pd.concat([top_set_by_date(ctx.signals, int(l)) for l in lags], ignore_index=True)
    overlap_summary = overlap.groupby("lag").agg(
        average_overlap_count=("overlap_count", "mean"),
        average_overlap_percentage=("overlap_pct", "mean"),
        median_overlap=("overlap_count", "median"),
        min_overlap=("overlap_count", "min"),
        max_overlap=("overlap_count", "max"),
        implied_turnover=("implied_turnover", "mean"),
    ).reset_index()
    overlap_summary.to_csv(PHASE5_ROOT / "tables" / "lagged_signal_overlap.csv", index=False)

    stability_rows = []
    for lag in lags:
        score_corr = signals.groupby("ticker")["signal_score"].apply(lambda s: s.autocorr(lag=int(lag))).mean()
        rank_corrs = []
        for _, g in ctx.signals.groupby("Date", sort=True):
            pass
        dates = sorted(ctx.signals["Date"].unique())
        for i in range(int(lag), len(dates)):
            a = ctx.signals[ctx.signals["Date"] == dates[i]][["ticker", "daily_rank"]]
            b = ctx.signals[ctx.signals["Date"] == dates[i - int(lag)]][["ticker", "daily_rank"]].rename(columns={"daily_rank": "prev_rank"})
            m = a.merge(b, on="ticker")
            if len(m) > 5:
                rank_corrs.append(m["daily_rank"].corr(m["prev_rank"], method="spearman"))
        stability_rows.append({"lag": lag, "score_autocorrelation": float(score_corr), "rank_correlation": float(np.nanmean(rank_corrs)), "mean_abs_rank_change": float(np.nan)})
    stability = pd.DataFrame(stability_rows)
    stability.to_csv(PHASE5_ROOT / "tables" / "score_stability.csv", index=False)

    rebalance_map = {"daily": 1, "2D": 2, "5D": 5, "W": 5, "M": 21}
    rb_rows = []
    chart = pd.DataFrame()
    for label in cfg["rebalance_frequencies"]:
        rb = rebalance_map.get(label, 5)
        eq, tr, _, m = simulate_variant(ctx, f"rebalance_{label}", "champion", "ma100_ma200", rebalance_days=rb)
        m["rebalance_frequency"] = label
        rb_rows.append(m)
        if chart.empty:
            chart["Date"] = eq["Date"]
        chart[label] = eq["equity"] / eq["equity"].iloc[0] - 1.0
    rb_df = pd.DataFrame(rb_rows)
    rb_df.to_csv(PHASE5_ROOT / "tables" / "rebalance_redundancy.csv", index=False)
    save_chart(overlap_summary, "lag", ["average_overlap_percentage", "implied_turnover"], PHASE5_ROOT / "charts" / "top20_overlap_by_lag.png", "Top20 overlap by lag")
    save_chart(chart, "Date", [c for c in chart.columns if c != "Date"], PHASE5_ROOT / "charts" / "rebalance_frequency_comparison.png", "Rebalance frequency comparison")

    lag1_overlap = float(overlap_summary[overlap_summary["lag"] == 1]["average_overlap_percentage"].iloc[0])
    lag1_perf = rb_df[rb_df["rebalance_frequency"] == "daily"]["total_return"].iloc[0] if "daily" in rb_df["rebalance_frequency"].values else np.nan
    if lag1_overlap > 0.75:
        interpretation = "HEALTHY_PERSISTENT_SIGNAL"
    elif rb_df["total_return"].max() <= rb_df[rb_df["rebalance_frequency"] == "5D"]["total_return"].iloc[0] * 1.05:
        interpretation = "REBALANCE_REDUNDANT"
    else:
        interpretation = "INCONCLUSIVE"
    audit = {"interpretation": interpretation, "lag1_overlap_pct": lag1_overlap, "rebalance_rows": rb_rows}
    write_json(audit, PHASE5_ROOT / "audit" / "lagged_signal_diagnosis.json")
    report = ["# Lagged Signal Diagnosis", "", f"Interpretation: {interpretation}", "", "## Overlap", "```csv", overlap_summary.to_csv(index=False).strip(), "```", "", "## Rebalance", "```csv", rb_df.to_csv(index=False).strip(), "```"]
    (PHASE5_ROOT / "reports" / "lagged_signal_diagnosis.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE lagged signal diagnosis interpretation={interpretation}", "risk_15_lagged_signal_diagnosis.log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

