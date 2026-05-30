#!/usr/bin/env python3
from __future__ import annotations

import pandas as pd

from risk_model_utils import RISK_ROOT, SERIOUS_ROOT, ensure_risk_dirs, log_event


def main() -> int:
    ensure_risk_dirs()
    log_path = RISK_ROOT / "logs" / "risk_02_compare_risk_strategies.log"
    log_event("START risk strategy comparison", log_path)
    old = pd.read_csv(SERIOUS_ROOT / "reports" / "backtest_summary.csv")
    old["family"] = "old"
    new = pd.read_csv(RISK_ROOT / "reports" / "risk_strategy_summary_new_only.csv")
    new["family"] = "risk_managed"
    common = sorted(set(old.columns) | set(new.columns))
    summary = pd.concat([old.reindex(columns=common), new.reindex(columns=common)], ignore_index=True)
    summary["beats_spy"] = summary["total_return"] > summary["spy_buy_hold_return"]
    summary["beats_equal_weight"] = summary["total_return"] > summary["equal_weight_universe_return"]
    summary["drawdown_under_25pct"] = summary["max_drawdown"] >= -0.25
    summary["risk_score"] = (
        summary["sharpe"].fillna(-9) * 2
        + summary["total_return"].fillna(0)
        + summary["max_drawdown"].fillna(-1).clip(lower=-1)
        + summary["beats_spy"].astype(int) * 0.5
        + summary["drawdown_under_25pct"].astype(int) * 0.5
    )
    summary = summary.sort_values("risk_score", ascending=False)
    summary.to_csv(RISK_ROOT / "reports" / "risk_strategy_summary.csv", index=False)
    best = summary[summary["family"] == "risk_managed"].sort_values("risk_score", ascending=False).iloc[0]
    report = [
        "# Risk Strategy Comparison",
        "",
        f"Best risk-managed strategy: {best['strategy']}",
        f"Return: {best['total_return']:.4f}",
        f"Sharpe: {best['sharpe']:.4f}",
        f"Max drawdown: {best['max_drawdown']:.4f}",
        f"Beats SPY: {bool(best['beats_spy'])}",
        f"Beats equal-weight: {bool(best['beats_equal_weight'])}",
        "",
        "## Full Comparison",
        "```csv",
        summary.to_csv(index=False).strip(),
        "```",
    ]
    (RISK_ROOT / "reports" / "risk_strategy_report.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE best_risk_strategy={best['strategy']}", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

