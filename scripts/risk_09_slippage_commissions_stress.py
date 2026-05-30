#!/usr/bin/env python3
from __future__ import annotations

import pandas as pd

from risk_phase4_utils import PHASE4_ROOT, config, ensure_phase4_dirs, log_event, metrics_from_equity, read_inputs, save_chart


def recalc_cost_equity(eq: pd.DataFrame, trades: pd.DataFrame, cost_per_turnover: float, scenario: str, cfg: dict) -> tuple[pd.DataFrame, dict]:
    out = eq.copy()
    out["Date"] = pd.to_datetime(out["Date"])
    equity = float(out["equity"].iloc[0])
    equities = [equity]
    period_returns = [0.0]
    cost_returns = [0.0]
    total_cost_cash = 0.0
    for _, row in out.iloc[1:].iterrows():
        gross = float(row.get("gross_return", 0.0))
        turnover = float(row.get("turnover", 0.0))
        cost_return = cost_per_turnover * turnover
        total_cost_cash += equity * cost_return
        net = gross - cost_return
        equity *= max(0.0, 1.0 + net)
        equities.append(equity)
        period_returns.append(net)
        cost_returns.append(cost_return)
    out["equity"] = equities
    out["period_return"] = period_returns
    out["cost_return"] = cost_returns
    metrics = metrics_from_equity(out, trades, cfg, scenario)
    metrics["scenario"] = scenario
    metrics["cost_per_turnover"] = cost_per_turnover
    metrics["estimated_total_cost_cash"] = float(total_cost_cash)
    return out, metrics


def main() -> int:
    ensure_phase4_dirs()
    log_event("START slippage/commission stress", "risk_09_slippage_commissions_stress.log")
    cfg = config()
    _, eq, trades, _, _ = read_inputs(cfg)
    metrics = []
    chart = pd.DataFrame({"Date": pd.to_datetime(eq["Date"])})
    baseline_return = None
    for scenario, scfg in cfg["cost_scenarios"].items():
        out, row = recalc_cost_equity(eq, trades, float(scfg["cost_per_turnover"]), scenario, cfg)
        out.to_csv(PHASE4_ROOT / "tables" / f"cost_stress_{scenario}_equity.csv", index=False)
        chart[scenario] = out["equity"] / out["equity"].iloc[0] - 1.0
        if scenario == "zero_cost":
            baseline_return = row["total_return"]
        row["return_delta_vs_zero_cost"] = row["total_return"] - baseline_return if baseline_return is not None else 0.0
        metrics.append(row)
    df = pd.DataFrame(metrics)
    df.to_csv(PHASE4_ROOT / "tables" / "cost_stress_metrics.csv", index=False)
    save_chart(chart, "Date", [c for c in chart.columns if c != "Date"], PHASE4_ROOT / "charts" / "cost_stress_equity_curves.png", "Cost stress equity curves")
    realistic = df[df["scenario"] == "realistic"].iloc[0]
    status = "PASS" if realistic["sharpe"] >= cfg["min_allowed_sharpe"] and realistic["max_drawdown"] >= cfg["max_allowed_drawdown"] else "WARNING"
    report = [
        "# Slippage & Commissions Stress",
        "",
        f"Status: {status}",
        "Costs are applied as percent penalty on turnover: net_return = gross_return - cost_per_turnover * turnover.",
        "",
        "```csv",
        df.to_csv(index=False).strip(),
        "```",
    ]
    (PHASE4_ROOT / "reports" / "slippage_commissions_report.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE slippage/commission stress status={status}", "risk_09_slippage_commissions_stress.log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
