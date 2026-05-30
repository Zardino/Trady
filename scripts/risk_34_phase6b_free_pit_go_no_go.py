#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from risk_phase6b_utils import PHASE6B_ROOT, config, ensure_dirs, load_json, log, write_json, write_md


def main() -> int:
    ensure_dirs()
    log("START Phase 6B GO/NO-GO", "risk_34_phase6b_free_pit_go_no_go.log")
    cfg = config()
    cross = load_json(PHASE6B_ROOT / "audit" / "cross_source_audit.json")
    build = load_json(PHASE6B_ROOT / "audit" / "free_pit_universe_build_audit.json")
    impact_path = PHASE6B_ROOT / "audit" / "free_pit_survivorship_impact_audit.json"
    impact = load_json(impact_path) if impact_path.exists() else {}
    summary = pd.read_csv(PHASE6B_ROOT / "tables" / "free_pit_survivorship_impact_summary.csv") if (PHASE6B_ROOT / "tables" / "free_pit_survivorship_impact_summary.csv").exists() else pd.DataFrame()
    warnings = []
    cross_decision = cross.get("decision", "ONLY_PROXY_AVAILABLE")
    source_mode = build.get("source_mode", "unknown")
    if cross_decision not in {"FREE_PIT_USABLE", "FREE_PIT_USABLE_WITH_WARNINGS"}:
        warnings.append(f"Free PIT not cross-source validated: {cross_decision}.")
    if source_mode in {"proxy_only", "single_source_best_effort"}:
        warnings.append(f"Universe source mode is {source_mode}; do not treat as institutional point-in-time validation.")
    free = summary[summary["universe_name"] == "FREE_PIT_UNIVERSE"] if not summary.empty else pd.DataFrame()
    if not impact:
        decision = "FREE_PIT_DATA_QUALITY_BLOCKED"
        warnings.append("Free PIT survivorship impact audit missing; rerun risk_33 required.")
    elif free.empty:
        decision = "FREE_PIT_DATA_QUALITY_BLOCKED"
    elif cross_decision not in {"FREE_PIT_USABLE", "FREE_PIT_USABLE_WITH_WARNINGS"}:
        decision = "FREE_PIT_INCONCLUSIVE"
    else:
        ret = float(free["total_return"].iloc[0])
        capture = float(free["return_capture_vs_official"].iloc[0])
        if ret <= 0 or capture < 0.35:
            decision = "FREE_PIT_FAIL"
        elif capture < 0.70 or cross_decision == "FREE_PIT_USABLE_WITH_WARNINGS":
            decision = "FREE_PIT_WEAKENED_BUT_STILL_INTERESTING"
        else:
            decision = "FREE_PIT_VALIDATED_FOR_PAPER_READINESS"
    out = {
        "decision": decision,
        "cross_source_decision": cross_decision,
        "source_mode": source_mode,
        "official_champion_return": impact.get("official_champion_return"),
        "free_pit_return": impact.get("free_pit_return"),
        "return_delta": impact.get("return_delta"),
        "free_pit_drawdown": impact.get("free_pit_drawdown"),
        "average_ticker_count": impact.get("average_ticker_count"),
        "warnings": warnings,
        "next_step": "PAPER_TRADING_READINESS" if decision in {"FREE_PIT_VALIDATED_FOR_PAPER_READINESS", "FREE_PIT_WEAKENED_BUT_STILL_INTERESTING"} else "Blocked before PAPER_TRADING_READINESS",
    }
    write_json(out, PHASE6B_ROOT / "audit" / "phase6b_go_no_go.json")
    pd.DataFrame([out]).to_csv(PHASE6B_ROOT / "tables" / "phase6b_decision_summary.csv", index=False)
    report = ["# Phase 6B Free PIT GO / NO-GO", "", f"Decision: **{decision}**", f"Cross-source decision: {cross_decision}", f"Source mode: {source_mode}", "", "## Warnings", "", *[f"- {w}" for w in warnings]]
    write_md(report, PHASE6B_ROOT / "reports" / "phase6b_go_no_go.md")
    log(f"DONE Phase 6B decision={decision}", "risk_34_phase6b_free_pit_go_no_go.log")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
