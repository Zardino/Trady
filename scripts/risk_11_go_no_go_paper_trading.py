#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from risk_phase4_utils import PHASE4_ROOT, config, ensure_phase4_dirs, log_event, write_json


def main() -> int:
    ensure_phase4_dirs()
    log_event("START GO/NO-GO decision", "risk_11_go_no_go_paper_trading.log")
    cfg = config()
    anti = json.loads((PHASE4_ROOT / "audit" / "anti_leakage_audit.json").read_text(encoding="utf-8"))
    cost = pd.read_csv(PHASE4_ROOT / "tables" / "cost_stress_metrics.csv")
    walk = pd.read_csv(PHASE4_ROOT / "tables" / "walkforward_metrics.csv")
    survivorship = json.loads((PHASE4_ROOT / "audit" / "survivorship_bias_audit.json").read_text(encoding="utf-8"))
    realistic = cost[cost["scenario"] == "realistic"].iloc[0]
    annual = walk[walk["window"].astype(str).isin(["2022", "2023", "2024"])]
    positive_years = int((annual["total_return"] > 0).sum()) if len(annual) else 0
    negative_controls = pd.read_csv(PHASE4_ROOT / "tables" / "negative_controls.csv")
    champion_return = float(anti["original_metrics"]["total_return"])
    suspicious_controls = negative_controls[negative_controls["total_return"] >= champion_return * float(cfg.get("negative_control_warning_ratio", 0.80))]
    leakage_critical = anti["status"] == "FAIL" or any(x["severity"] == "critical" and x["status"] == "FAIL" for x in anti["checks"])
    checks = {
        "no_critical_leakage": not leakage_critical,
        "realistic_sharpe_ok": float(realistic["sharpe"]) >= float(cfg["min_allowed_sharpe"]),
        "realistic_drawdown_ok": float(realistic["max_drawdown"]) >= float(cfg["max_allowed_drawdown"]),
        "beats_spy_realistic": float(realistic["total_return"]) > float(realistic["spy_return"]),
        "captures_70pct_equal_weight_realistic": float(realistic["total_return"]) >= float(cfg["min_equal_weight_capture"]) * float(realistic["equal_weight_universe_return"]),
        "turnover_ok": float(realistic["turnover_average"]) <= float(cfg["max_allowed_turnover"]),
        "negative_controls_ok": len(suspicious_controls) == 0,
        "not_one_year_only": positive_years >= 2,
        "survivorship_documented": survivorship["risk"] in {"LOW", "HIGH"},
    }
    if leakage_critical:
        decision = "INVALID_BACKTEST_LEAKAGE_RISK"
    elif not all(v for k, v in checks.items() if k != "survivorship_documented"):
        decision = "NO_GO_REQUIRES_FIXES"
    elif survivorship["risk"] == "HIGH":
        decision = "PAPER_TRADING_ONLY_WITH_WARNINGS"
    else:
        decision = "GO_FOR_REALISTIC_PAPER_TRADING"
    rows = [{"criterion": k, "pass": v} for k, v in checks.items()]
    rows.append({"criterion": "final_decision", "pass": decision})
    summary = pd.DataFrame(rows)
    summary.to_csv(PHASE4_ROOT / "tables" / "go_no_go_summary.csv", index=False)
    out = {
        "decision": decision,
        "checks": checks,
        "realistic_cost_metrics": realistic.to_dict(),
        "survivorship_risk": survivorship["risk"],
        "suspicious_negative_controls": suspicious_controls.to_dict(orient="records"),
    }
    write_json(out, PHASE4_ROOT / "audit" / "go_no_go_decision.json")
    blocking = [k for k, v in checks.items() if not v]
    report = [
        "# GO / NO GO Paper Trading Decision",
        "",
        f"Final decision: {decision}",
        "",
        "## Realistic Cost Metrics",
        realistic.to_json(),
        "",
        "## Checks",
        json.dumps(checks, indent=2, sort_keys=True),
        "",
        "## Blocking / Warning Items",
        "\n".join(f"- {x}" for x in blocking) if blocking else "- none",
        "",
        f"Survivorship risk: {survivorship['risk']}",
        "",
        "No broker connection was made. No live or paper orders were sent.",
    ]
    (PHASE4_ROOT / "reports" / "go_no_go_paper_trading.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE GO/NO-GO decision={decision}", "risk_11_go_no_go_paper_trading.log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

