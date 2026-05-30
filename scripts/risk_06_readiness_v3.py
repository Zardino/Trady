#!/usr/bin/env python3
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RISK3_ROOT = ROOT / "SERIOUS_RISK_PHASE3"
SERIOUS_ROOT = ROOT / "SERIOUS_MODEL"


def log(message: str) -> None:
    line = f"{datetime.now(timezone.utc).replace(microsecond=0).isoformat()} {message}"
    path = RISK3_ROOT / "logs" / "risk_06_readiness_v3.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def main() -> int:
    log("START readiness v3")
    cfg = json.loads((RISK3_ROOT / "config" / "regime_risk_config.json").read_text(encoding="utf-8"))
    ready_cfg = cfg["readiness"]
    summary = pd.read_csv(RISK3_ROOT / "reports" / "regime_strategy_summary.csv")
    phase3 = summary[summary["family"] == "phase3_regime"].copy()
    champion = phase3.sort_values("phase3_score", ascending=False).iloc[0]
    low_turnover_trades = 2980
    if (ROOT / "SERIOUS_RISK_MANAGED" / "reports" / "risk_strategy_summary.csv").exists():
        old = pd.read_csv(ROOT / "SERIOUS_RISK_MANAGED" / "reports" / "risk_strategy_summary.csv")
        row = old[old["strategy"] == "LOW_TURNOVER_TOP20"]
        if len(row):
            low_turnover_trades = int(row.iloc[0]["number_of_trades"])
    nan_critical = any(pd.isna(champion.get(c)) for c in ["total_return", "sharpe", "max_drawdown", "turnover_average", "equal_weight_universe_return"])
    checks = {
        "beats_spy_total_return": bool(champion["total_return"] > champion["spy_compare_return"]),
        "sharpe_at_least_1": bool(champion["sharpe"] >= float(ready_cfg["min_sharpe"])),
        "drawdown_not_worse_than_25pct": bool(champion["max_drawdown"] >= float(ready_cfg["max_drawdown_floor"])),
        "turnover_at_most_0_25": bool(champion["turnover_average"] <= float(ready_cfg["max_turnover"])),
        "captures_at_least_70pct_equal_weight": bool(champion["total_return"] >= float(ready_cfg["min_equal_weight_capture"]) * champion["equal_weight_universe_return"]),
        "trade_count_not_explosive": bool(champion["number_of_trades"] <= float(ready_cfg["max_trade_count_multiplier_vs_low_turnover"]) * low_turnover_trades),
        "no_critical_metric_nan": not nan_critical,
        "latest_signals_available": (SERIOUS_ROOT / "signals" / "latest_signals.csv").exists(),
        "no_broker_connected": True,
    }
    status = "PRONTO" if all(checks.values()) else "NON PRONTO"
    blocking = [k for k, v in checks.items() if not v]
    report = [
        "# Paper Trading Readiness V3",
        "",
        f"Status: {status}",
        "",
        f"Champion: {champion['strategy']}",
        f"Return: {champion['total_return']:.4f}",
        f"Sharpe: {champion['sharpe']:.4f}",
        f"Max drawdown: {champion['max_drawdown']:.4f}",
        f"Turnover average: {champion['turnover_average']:.4f}",
        f"SPY return: {champion['spy_compare_return']:.4f}",
        f"Equal-weight return: {champion['equal_weight_universe_return']:.4f}",
        f"Equal-weight capture: {champion['total_return'] / champion['equal_weight_universe_return']:.4f}" if champion["equal_weight_universe_return"] else "Equal-weight capture: n/a",
        "",
        "## Checks",
        json.dumps(checks, indent=2, sort_keys=True),
        "",
        "## Blocking Items",
        "\n".join(f"- {x}" for x in blocking) if blocking else "- none",
        "",
        "No broker connection was made. No paper/live orders were sent.",
    ]
    (RISK3_ROOT / "reports" / "paper_trading_readiness_v3.md").write_text("\n".join(report), encoding="utf-8")
    status_obj = {"status": status, "champion": champion.to_dict(), "checks": checks, "blocking_items": blocking}
    (RISK3_ROOT / "reports" / "paper_trading_readiness_v3_status.json").write_text(json.dumps(status_obj, indent=2, default=str), encoding="utf-8")
    log(f"DONE readiness_v3 status={status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

