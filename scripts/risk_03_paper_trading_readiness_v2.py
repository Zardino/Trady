#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from risk_model_utils import RISK_ROOT, SERIOUS_ROOT, ensure_risk_dirs, log_event, write_json


def main() -> int:
    ensure_risk_dirs()
    log_path = RISK_ROOT / "logs" / "risk_03_paper_trading_readiness_v2.log"
    log_event("START readiness v2", log_path)
    summary = pd.read_csv(RISK_ROOT / "reports" / "risk_strategy_summary.csv")
    risk_only = summary[summary["family"] == "risk_managed"].copy()
    best = risk_only.sort_values("risk_score", ascending=False).iloc[0]
    latest_exists = (SERIOUS_MODEL := SERIOUS_ROOT / "signals" / "latest_signals.csv").exists()
    checks = {
        "champion_model_approved": (SERIOUS_ROOT / "models" / "champion" / "champion_metadata.json").exists(),
        "strategy_beats_spy": bool(best["beats_spy"]),
        "drawdown_preferably_under_25pct": float(best["max_drawdown"]) >= -0.25,
        "sharpe_preferably_at_least_0_8": float(best["sharpe"]) >= 0.8,
        "costs_and_slippage_included": float(best["commission_pct"]) > 0 and float(best["slippage_pct"]) > 0,
        "trade_count_sufficient": int(best["number_of_trades"]) >= 100,
        "latest_signals_available": latest_exists,
        "no_broker_connected": True,
    }
    ready = all(checks.values())
    status = "PRONTO" if ready else "NON PRONTO"
    blocking = [k for k, v in checks.items() if not v]
    report = [
        "# Paper Trading Readiness V2",
        "",
        f"Status: {status}",
        "",
        f"Best risk-managed strategy: {best['strategy']}",
        f"Return: {best['total_return']:.4f}",
        f"Sharpe: {best['sharpe']:.4f}",
        f"Max drawdown: {best['max_drawdown']:.4f}",
        f"SPY return: {best['spy_buy_hold_return']:.4f}",
        f"Equal-weight return: {best['equal_weight_universe_return']:.4f}",
        "",
        "## Checks",
        json.dumps(checks, indent=2, sort_keys=True),
        "",
        "## Blocking Items",
        "\n".join(f"- {x}" for x in blocking) if blocking else "- none",
        "",
        "No broker connection was made. No live or paper orders were sent.",
    ]
    (RISK_ROOT / "reports" / "paper_trading_readiness_v2.md").write_text("\n".join(report), encoding="utf-8")
    write_json({"status": status, "best_strategy": best.to_dict(), "checks": checks, "blocking_items": blocking}, RISK_ROOT / "reports" / "paper_trading_readiness_v2_status.json")
    log_event(f"DONE readiness_v2 status={status}", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

