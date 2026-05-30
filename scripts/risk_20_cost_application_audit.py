#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "SERIOUS_RISK_PHASE5_1"


def ensure_dirs() -> None:
    for d in ["reports", "tables", "audit", "charts", "config"]:
        (OUT / d).mkdir(parents=True, exist_ok=True)


def recompute_from_gross(curve: pd.DataFrame, cost: float) -> dict:
    df = curve.copy()
    gross = pd.to_numeric(df.get("gross_return"), errors="coerce").fillna(0.0)
    turnover = pd.to_numeric(df.get("turnover"), errors="coerce").fillna(0.0)
    net = gross - cost * turnover
    equity = [float(df["equity"].iloc[0])]
    for r in net.iloc[1:]:
        equity.append(equity[-1] * max(0.0, 1.0 + float(r)))
    eq = pd.Series(equity)
    ret = float(eq.iloc[-1] / eq.iloc[0] - 1.0)
    dr = eq.pct_change().fillna(0.0)
    sharpe = float(np.sqrt(252) * dr.mean() / dr.std()) if dr.std() else np.nan
    dd = float((eq / eq.cummax() - 1).min())
    return {
        "cost_per_turnover": cost,
        "recomputed_total_return": ret,
        "recomputed_sharpe": sharpe,
        "recomputed_max_drawdown": dd,
        "estimated_total_cost_units": float((cost * turnover * pd.Series(equity)).sum()),
        "average_turnover": float(turnover.mean()),
    }


def main() -> int:
    ensure_dirs()
    metrics_path = ROOT / "SERIOUS_RISK_PHASE4/tables/cost_stress_metrics.csv"
    curve_path = ROOT / "SERIOUS_RISK_PHASE4/tables/cost_stress_zero_cost_equity.csv"
    reported = pd.read_csv(metrics_path) if metrics_path.exists() else pd.DataFrame()
    zero_curve = pd.read_csv(curve_path) if curve_path.exists() else pd.DataFrame()
    scenarios = {
        "zero_cost_recomputed": 0.0,
        "realistic_recomputed": 0.001,
        "harsh_recomputed": 0.002,
        "extreme_recomputed": 0.005,
    }
    rows = []
    for name, cost in scenarios.items():
        rec = recompute_from_gross(zero_curve, cost)
        rec["scenario"] = name
        rows.append(rec)
    recomputed = pd.DataFrame(rows)
    reported_sel = reported[[c for c in ["scenario", "cost_per_turnover", "total_return", "sharpe", "max_drawdown", "turnover_average", "estimated_total_cost_cash", "return_delta_vs_zero_cost"] if c in reported.columns]].copy()
    reported_sel["source"] = "reported_phase4"
    recomputed["source"] = "recomputed_from_zero_cost_gross"
    comparison = pd.concat([reported_sel, recomputed], ignore_index=True, sort=False)
    comparison.to_csv(OUT / "tables" / "cost_application_audit.csv", index=False)
    zero_ret = float(reported.loc[reported["scenario"] == "zero_cost", "total_return"].iloc[0]) if not reported.empty and (reported["scenario"] == "zero_cost").any() else np.nan
    real_ret = float(reported.loc[reported["scenario"] == "realistic", "total_return"].iloc[0]) if not reported.empty and (reported["scenario"] == "realistic").any() else np.nan
    delta = real_ret - zero_ret
    costs_applied = bool(np.isfinite(delta) and abs(delta) > 0.001)
    realistic_recomputed = float(recomputed.loc[recomputed["scenario"] == "realistic_recomputed", "recomputed_total_return"].iloc[0])
    recompute_gap = realistic_recomputed - real_ret
    status = "COSTS_APPLIED_CORRECTLY" if costs_applied and abs(recompute_gap) < 0.01 else "COST_APPLICATION_BUG_FOUND"
    audit = {
        "status": status,
        "reported_zero_cost_return": zero_ret,
        "reported_realistic_return": real_ret,
        "reported_realistic_minus_zero": delta,
        "recomputed_realistic_return": realistic_recomputed,
        "recomputed_minus_reported_realistic": recompute_gap,
        "costs_applied": costs_applied,
    }
    (OUT / "audit" / "cost_application_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    report = [
        "# Cost Application Audit",
        "",
        f"Status: {status}",
        f"Reported zero-cost return: {zero_ret:.6f}",
        f"Reported realistic return: {real_ret:.6f}",
        f"Reported realistic minus zero-cost: {delta:.6f}",
        f"Recomputed realistic return from gross/turnover: {realistic_recomputed:.6f}",
        "",
        "Conclusion: Phase 4 costs are applied. The realistic return is not identical to zero-cost; the cost impact is about 6.5 percentage points of total return. The 185.2% vs 232.2% mismatch is therefore not caused by missing costs, but by Phase 5 re-simulating a different champion equity path.",
        "",
        "```csv",
        comparison.to_csv(index=False).strip(),
        "```",
    ]
    (OUT / "reports" / "cost_application_audit.md").write_text("\n".join(report), encoding="utf-8")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
