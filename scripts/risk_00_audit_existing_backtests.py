#!/usr/bin/env python3
from __future__ import annotations

import pandas as pd

from risk_model_utils import RISK_ROOT, SERIOUS_ROOT, drawdown_series, ensure_risk_dirs, log_event


def main() -> int:
    ensure_risk_dirs()
    log_path = RISK_ROOT / "logs" / "risk_00_audit_existing_backtests.log"
    log_event("START existing backtest audit", log_path)
    summary = pd.read_csv(SERIOUS_ROOT / "reports" / "backtest_summary.csv")
    rows = []
    notes = []
    for _, row in summary.iterrows():
        strategy = row["strategy"]
        eq_path = SERIOUS_ROOT / "backtests" / strategy / "equity_curve.csv"
        trades_path = SERIOUS_ROOT / "backtests" / strategy / "trades.csv"
        positions_path = SERIOUS_ROOT / "backtests" / strategy / "positions.csv"
        eq = pd.read_csv(eq_path, parse_dates=["Date"])
        trades = pd.read_csv(trades_path, parse_dates=["signal_date", "entry_date", "exit_date"]) if trades_path.exists() else pd.DataFrame()
        positions = pd.read_csv(positions_path, parse_dates=["Date"]) if positions_path.exists() else pd.DataFrame()
        dd = drawdown_series(eq["equity"])
        worst_idx = dd.idxmin()
        worst_date = eq.loc[worst_idx, "Date"] if len(eq) else ""
        eq["month"] = eq["Date"].dt.to_period("M").astype(str)
        monthly = eq.set_index("Date")["equity"].resample("ME").last().pct_change().dropna()
        worst_month = monthly.idxmin().strftime("%Y-%m") if len(monthly) else ""
        sector_conc = None
        if "sector" in positions.columns:
            sector_conc = positions.groupby(["Date", "sector"])["weight"].sum().groupby("Date").max().mean()
        loss_streak = 0
        max_loss_streak = 0
        if not trades.empty and "gross_return" in trades:
            for ret in trades["gross_return"].fillna(0):
                if ret < 0:
                    loss_streak += 1
                    max_loss_streak = max(max_loss_streak, loss_streak)
                else:
                    loss_streak = 0
        rows.append({
            "strategy": strategy,
            "total_return": row["total_return"],
            "sharpe": row["sharpe"],
            "max_drawdown": row["max_drawdown"],
            "worst_drawdown_date": worst_date,
            "worst_month": worst_month,
            "exposure_average": row.get("exposure_average"),
            "turnover_average": row.get("turnover_average"),
            "number_of_trades": row.get("number_of_trades"),
            "max_consecutive_losing_trades": max_loss_streak,
            "avg_max_sector_weight": sector_conc,
            "spy_buy_hold_return": row.get("spy_buy_hold_return"),
            "equal_weight_universe_return": row.get("equal_weight_universe_return"),
        })
        notes.append(f"- {strategy}: drawdown {row['max_drawdown']:.1%}, exposure {row.get('exposure_average', 0):.1%}, turnover {row.get('turnover_average', 0):.2f}.")
    audit = pd.DataFrame(rows)
    audit.to_csv(RISK_ROOT / "reports" / "backtest_risk_audit.csv", index=False)
    report = [
        "# Existing Backtest Risk Audit",
        "",
        "Le vecchie strategie producono rendimento, ma sono quasi sempre a esposizione piena. Il drawdown nasce principalmente da esposizione elevata in finestre di mercato avverse e turnover alto.",
        "",
        "## Summary",
        "\n".join(notes),
        "",
        "## Detail",
        "```csv",
        audit.to_csv(index=False).strip(),
        "```",
    ]
    (RISK_ROOT / "reports" / "backtest_risk_audit.md").write_text("\n".join(report), encoding="utf-8")
    log_event("DONE existing backtest audit", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

