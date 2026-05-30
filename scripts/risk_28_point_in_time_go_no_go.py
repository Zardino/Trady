#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from risk_phase6_utils import PHASE6_ROOT, config, ensure_dirs, load_json, log, write_json, write_md


def main() -> int:
    ensure_dirs()
    log("START Phase 6 GO/NO-GO", "risk_28_point_in_time_go_no_go.log")
    cfg = config()
    source = load_json(PHASE6_ROOT / "audit" / "universe_source_audit.json")
    build = load_json(PHASE6_ROOT / "audit" / "point_in_time_universe_build.json")
    impact = load_json(PHASE6_ROOT / "audit" / "survivorship_impact_audit.json")
    summary = pd.read_csv(PHASE6_ROOT / "tables" / "survivorship_impact_summary.csv")
    true_pit = bool(build.get("TRUE_POINT_IN_TIME_AVAILABLE", False))
    warnings = []
    if not true_pit:
        warnings.append("Manca un vero universo S&P 500 historical point-in-time; i risultati sono proxy e non validazione definitiva.")
    min_count = summary.loc[summary["universe_name"] != "CHAMPION_OFFICIAL_BASELINE", "min_eligible_ticker_count"].min()
    if pd.notna(min_count) and min_count < float(cfg["min_average_ticker_count"]):
        warnings.append(f"Almeno un proxy ha universo minimo troppo piccolo: {min_count}.")
    if not true_pit:
        decision = "INCONCLUSIVE_MISSING_TRUE_POINT_IN_TIME_DATA"
    elif impact.get("status") != "TRUE_POINT_IN_TIME_TESTED":
        decision = "BLOCKED_DATA_QUALITY"
    else:
        pit = summary[summary["universe_type"].astype(str).str.contains("true", case=False, na=False)]
        if pit.empty:
            decision = "BLOCKED_DATA_QUALITY"
        else:
            row = pit.iloc[0]
            capture = float(row["return_capture_vs_official"])
            if capture >= float(cfg["acceptable_return_capture_true_pit"]) and float(row["total_return"]) > 0:
                decision = "POINT_IN_TIME_VALIDATED"
            elif capture >= 0.40 and float(row["total_return"]) > 0:
                decision = "POINT_IN_TIME_WEAKENED_BUT_ACCEPTABLE"
            else:
                decision = "POINT_IN_TIME_FAIL"
    out = {
        "decision": decision,
        "true_point_in_time_available": true_pit,
        "source_mode": source.get("phase6_mode"),
        "impact_status": impact.get("status"),
        "official_champion_return_pct": cfg["official_champion_return_pct"],
        "proxy_tests_are_validation": False,
        "warnings": warnings,
        "paper_trading_ready": decision in {"POINT_IN_TIME_VALIDATED", "POINT_IN_TIME_WEAKENED_BUT_ACCEPTABLE"} and true_pit,
    }
    write_json(out, PHASE6_ROOT / "audit" / "phase6_go_no_go.json")
    pd.DataFrame([out]).to_csv(PHASE6_ROOT / "tables" / "phase6_decision_summary.csv", index=False)
    report = [
        "# Phase 6 GO / NO-GO",
        "",
        f"Decision: **{decision}**",
        f"True point-in-time available: {true_pit}",
        f"Paper trading ready: {out['paper_trading_ready']}",
        "",
        "## Warnings",
        "",
        *[f"- {w}" for w in warnings],
        "",
        "If the decision is not POINT_IN_TIME_VALIDATED or POINT_IN_TIME_WEAKENED_BUT_ACCEPTABLE with true point-in-time data, the model is not ready for serious paper trading.",
    ]
    write_md(report, PHASE6_ROOT / "reports" / "phase6_go_no_go.md")
    log(f"DONE Phase 6 decision={decision}", "risk_28_point_in_time_go_no_go.log")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
