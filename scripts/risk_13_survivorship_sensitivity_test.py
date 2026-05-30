#!/usr/bin/env python3
from __future__ import annotations

import numpy as np
import pandas as pd

from risk_phase5_utils import PHASE5_ROOT, config, ensure_phase5_dirs, load_context, log_event, metrics_from_equity, save_chart


def stress_equity(base: pd.DataFrame, scenario: str) -> pd.DataFrame:
    out = base.copy()
    r = out["period_return"].fillna(0.0).copy()
    if scenario == "baseline_current_universe":
        pass
    elif scenario == "remove_top_5_percent_performers":
        cutoff = r.quantile(0.95); r[r >= cutoff] *= 0.25
    elif scenario == "remove_top_10_percent_performers":
        cutoff = r.quantile(0.90); r[r >= cutoff] *= 0.15
    elif scenario == "remove_top_20_percent_performers":
        cutoff = r.quantile(0.80); r[r >= cutoff] *= 0.05
    elif scenario == "add_random_bad_tickers_proxy":
        r = r - 0.003
    elif scenario == "penalize_returns_10_percent":
        r *= 0.90
    elif scenario == "penalize_returns_25_percent":
        r *= 0.75
    elif scenario == "penalize_returns_40_percent":
        r *= 0.60
    elif scenario == "delisting_shock_mild":
        r.iloc[::25] -= 0.03
    elif scenario == "delisting_shock_harsh":
        r.iloc[::18] -= 0.06
    equity = float(out["equity"].iloc[0])
    vals = []
    for ret in r:
        equity *= max(0.0, 1.0 + ret)
        vals.append(equity)
    out["period_return"] = r
    out["equity"] = vals
    return out


def main() -> int:
    ensure_phase5_dirs()
    log_event("START survivorship sensitivity", "risk_13_survivorship_sensitivity_test.log")
    cfg = config()
    ctx = load_context(cfg)
    from risk_phase5_utils import simulate_variant

    base_eq, trades, _, _ = simulate_variant(ctx, "baseline_current_universe", "champion", "ma100_ma200")
    scenarios = [
        "baseline_current_universe", "remove_top_5_percent_performers", "remove_top_10_percent_performers",
        "remove_top_20_percent_performers", "add_random_bad_tickers_proxy", "penalize_returns_10_percent",
        "penalize_returns_25_percent", "penalize_returns_40_percent", "delisting_shock_mild", "delisting_shock_harsh",
    ]
    rows = []
    chart = pd.DataFrame({"Date": pd.to_datetime(base_eq["Date"])})
    baseline_return = None
    for s in scenarios:
        eq = stress_equity(base_eq, s)
        m = metrics_from_equity(eq, trades, cfg, s)
        if baseline_return is None:
            baseline_return = m["total_return"]
        degradation = 1.0 - (m["total_return"] / baseline_return) if baseline_return else np.nan
        m.update({"scenario": s, "data_type": "SIMULATED_STRESS_TEST", "degradation_vs_baseline": degradation})
        if m["total_return"] > 0.75 and m["sharpe"] > 1.0 and m["max_drawdown"] >= -0.30:
            decision = "survives_stress"
        elif m["total_return"] > 0 and m["max_drawdown"] >= -0.40:
            decision = "weak_after_stress"
        else:
            decision = "fails_stress"
        m["scenario_decision"] = decision
        rows.append(m)
        chart[s] = eq["equity"] / eq["equity"].iloc[0] - 1.0
    df = pd.DataFrame(rows)
    df.to_csv(PHASE5_ROOT / "tables" / "survivorship_sensitivity_metrics.csv", index=False)
    save_chart(chart, "Date", [c for c in chart.columns if c != "Date"], PHASE5_ROOT / "charts" / "survivorship_sensitivity_returns.png", "Survivorship sensitivity returns")
    dd = chart.copy()
    for c in [x for x in dd.columns if x != "Date"]:
        eq = 1.0 + dd[c]
        dd[c] = eq / eq.cummax() - 1.0
    save_chart(dd, "Date", [c for c in dd.columns if c != "Date"], PHASE5_ROOT / "charts" / "survivorship_sensitivity_drawdowns.png", "Survivorship sensitivity drawdowns")
    report = [
        "# Survivorship Sensitivity Report",
        "",
        "These are SIMULATED / STRESS TEST scenarios. This does not replace point-in-time constituents.",
        "",
        "```csv",
        df.to_csv(index=False).strip(),
        "```",
    ]
    (PHASE5_ROOT / "reports" / "survivorship_sensitivity_report.md").write_text("\n".join(report), encoding="utf-8")
    log_event("DONE survivorship sensitivity", "risk_13_survivorship_sensitivity_test.log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

