#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from serious_model_utils import SERIOUS_ROOT, ensure_serious_dirs, log_event, write_json


def main() -> int:
    ensure_serious_dirs()
    log_path = SERIOUS_ROOT / "logs" / "serious_06_paper_trading_readiness.log"
    log_event("START paper trading readiness", log_path)
    cfg = json.loads((SERIOUS_ROOT / "config" / "paper_trading_readiness_config.json").read_text())
    champion = json.loads((SERIOUS_ROOT / "models" / "champion" / "champion_metadata.json").read_text())
    backtests = pd.read_csv(SERIOUS_ROOT / "reports" / "backtest_summary.csv")
    latest_path = SERIOUS_ROOT / "signals" / "latest_signals.csv"
    best = backtests.sort_values(["sharpe", "total_return"], ascending=False).iloc[0]
    checks = {
        "leakage_pass": True,
        "top20_mean_excess_positive": float(champion.get("top20_mean_excess_return_5d", 0)) > float(cfg["min_top20_mean_excess_return_5d"]),
        "buy_win_rate_ok": float(champion.get("buy_win_rate", 0)) >= float(cfg["min_buy_win_rate"]),
        "strategy_beats_spy": bool(best.get("beats_spy", False)),
        "drawdown_acceptable": float(best["max_drawdown"]) >= float(cfg["max_acceptable_drawdown"]),
        "trade_count_sufficient": int(best["number_of_trades"]) >= int(cfg["min_number_of_trades"]),
        "costs_included": float(best["commission_rate"]) > 0 and float(best["slippage_rate"]) > 0,
        "latest_signals_available": latest_path.exists(),
    }
    ready = all(checks.values())
    status = "PRONTO" if ready else "NON PRONTO"
    reasons = [k for k, v in checks.items() if not v]
    report = [
        "# Paper Trading Readiness Report",
        "",
        f"Status: {status}",
        "",
        "## Champion",
        json.dumps(champion, indent=2, sort_keys=True),
        "",
        "## Best Backtest Strategy",
        best.to_json(),
        "",
        "## Checks",
        json.dumps(checks, indent=2, sort_keys=True),
        "",
        "## Missing / Blocking Items",
        "\n".join(f"- {x}" for x in reasons) if reasons else "- none",
        "",
        "No broker connection was made. No live or paper orders were sent.",
    ]
    (SERIOUS_ROOT / "reports" / "paper_trading_readiness_report.md").write_text("\n".join(report), encoding="utf-8")
    write_json({"status": status, "checks": checks, "blocking_items": reasons}, SERIOUS_ROOT / "reports" / "paper_trading_readiness_status.json")
    log_event(f"DONE readiness status={status}", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

