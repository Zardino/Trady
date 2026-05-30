#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from risk_phase5_2_utils import PHASE5_2_ROOT, ensure_dirs, load_json, log, write_json


def main() -> int:
    ensure_dirs()
    log("START Phase 5.2 GO/NO-GO", "risk_24_phase5_2_go_no_go.log")
    attribution = load_json(PHASE5_2_ROOT / "audit" / "fixed_signal_attribution_audit.json")
    lagged = load_json(PHASE5_2_ROOT / "audit" / "fixed_lagged_signal_diagnosis.json")
    model = load_json(PHASE5_2_ROOT / "audit" / "fixed_model_value_judgment.json")
    try:
        pit = load_json(PHASE5_2_ROOT.parent / "SERIOUS_RISK_PHASE5" / "audit" / "point_in_time_constituents_audit.json")
    except Exception:
        pit = {"survivorship_bias_risk": "HIGH", "point_in_time_available": False}
    judgment = model.get("judgment", "UNKNOWN")
    survivorship_high = pit.get("survivorship_bias_risk") == "HIGH" or not pit.get("point_in_time_available", False)
    attribution_ok = attribution.get("attribution_status") == "FIXED_USES_OFFICIAL_BASELINE"
    if not attribution_ok:
        decision = "ATTRIBUTION_STILL_BUGGED"
    elif judgment in {"MODEL_ADDS_STRONG_VALUE", "MODEL_ADDS_MODERATE_VALUE"} and survivorship_high:
        decision = "MODEL_VALUE_CONFIRMED_BUT_SURVIVORSHIP_BLOCKED"
    elif judgment in {"MODEL_ADDS_STRONG_VALUE", "MODEL_ADDS_MODERATE_VALUE"}:
        decision = "READY_FOR_POINT_IN_TIME_UNIVERSE_FIX"
    elif judgment in {"MODEL_ADDS_WEAK_VALUE", "MODEL_VALUE_UNCLEAR"}:
        decision = "MODEL_VALUE_UNCLEAR_REQUIRES_MORE_AUDIT"
    else:
        decision = "NO_GO_MODEL_DOES_NOT_ADD_VALUE"
    warnings = []
    if survivorship_high:
        warnings.append("Survivorship bias HIGH: manca ancora universo point-in-time.")
    if lagged.get("interpretation") == "REBALANCE_REDUNDANT":
        warnings.append("Lagged signal molto persistente: ribilanciamento potrebbe essere ridondante.")
    warnings.extend(model.get("warnings", []))
    summary = {
        "decision": decision,
        "model_value_judgment": judgment,
        "lagged_signal_diagnosis": lagged.get("interpretation"),
        "official_champion_return": attribution.get("official_champion_return"),
        "random_top20_regime_capture": attribution.get("random_top20_regime_capture"),
        "regime_equal_weight_capture": attribution.get("regime_equal_weight_capture"),
        "inverted_capture": attribution.get("inverted_capture"),
        "survivorship_bias_high": survivorship_high,
        "warnings": warnings,
        "next_step": "Phase 6 Point-in-Time Universe Fix" if decision in {"MODEL_VALUE_CONFIRMED_BUT_SURVIVORSHIP_BLOCKED", "READY_FOR_POINT_IN_TIME_UNIVERSE_FIX"} else "Further audit required",
    }
    write_json(summary, PHASE5_2_ROOT / "audit" / "phase5_2_decision.json")
    pd.DataFrame([summary]).to_csv(PHASE5_2_ROOT / "tables" / "phase5_2_go_no_go_summary.csv", index=False)
    report = [
        "# Phase 5.2 GO / NO-GO",
        "",
        f"Decision: **{decision}**",
        f"Model value judgment: {judgment}",
        f"Lagged signal diagnosis: {lagged.get('interpretation')}",
        f"Official champion return: {attribution.get('official_champion_return')}",
        "",
        "## Warnings",
        "",
        *[f"- {w}" for w in warnings],
        "",
        "No paper-trading-ready decision is allowed while point-in-time universe is missing.",
    ]
    (PHASE5_2_ROOT / "reports" / "phase5_2_go_no_go.md").write_text("\n".join(report), encoding="utf-8")
    log(f"DONE Phase 5.2 decision {decision}", "risk_24_phase5_2_go_no_go.log")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
