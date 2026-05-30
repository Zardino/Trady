#!/usr/bin/env python3
from __future__ import annotations

import pandas as pd

from serious_model_utils import SERIOUS_ROOT, ensure_serious_dirs, log_event


def main() -> int:
    ensure_serious_dirs()
    log_path = SERIOUS_ROOT / "logs" / "serious_05_compare_backtests.log"
    log_event("START backtest comparison", log_path)
    summary = pd.read_csv(SERIOUS_ROOT / "reports" / "backtest_summary.csv")
    summary["excess_vs_spy"] = summary["total_return"] - summary["spy_buy_hold_return"]
    summary["beats_spy"] = summary["excess_vs_spy"] > 0
    summary = summary.sort_values(["sharpe", "total_return"], ascending=False)
    summary.to_csv(SERIOUS_ROOT / "reports" / "backtest_summary.csv", index=False)
    best = summary.iloc[0]
    report = [
        "# Backtest Comparison",
        "",
        f"Best strategy by Sharpe/return: {best['strategy']}",
        f"Total return: {best['total_return']:.4f}",
        f"SPY buy&hold return: {best['spy_buy_hold_return']:.4f}",
        f"Excess vs SPY: {best['excess_vs_spy']:.4f}",
        f"Max drawdown: {best['max_drawdown']:.4f}",
        "",
        "Costs include commission and slippage from config. FX is simplified 1:1 for this first simulation.",
        "",
        "```csv",
        summary.to_csv(index=False).strip(),
        "```",
    ]
    (SERIOUS_ROOT / "reports" / "backtest_report.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE best_strategy={best['strategy']}", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

