#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from risk_phase5_utils import PHASE5_ROOT, ensure_phase5_dirs, load_json, log_event, write_json


def read_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.exists():
        return default
    try:
        return load_json(path)
    except Exception as exc:
        return {"error": str(exc), **default}


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()


def decision_from_inputs(
    pit: dict[str, Any],
    model_value: dict[str, Any],
    lagged: dict[str, Any],
    attribution: dict[str, Any],
    sensitivity: pd.DataFrame,
) -> tuple[str, list[str], dict[str, bool]]:
    warnings: list[str] = []
    checks = {
        "point_in_time_membership_available": bool(pit.get("point_in_time_available", False)),
        "survivorship_bias_high": str(pit.get("survivorship_bias_risk", "")).upper() == "HIGH",
        "model_value_not_weak": str(model_value.get("judgment", "")).upper()
        in {"MODEL_ADDS_STRONG_VALUE", "MODEL_ADDS_MODERATE_VALUE"},
        "lagged_signal_explained": str(lagged.get("interpretation", "")).upper()
        in {"HEALTHY_PERSISTENT_SIGNAL", "REBALANCE_REDUNDANT"},
        "survivorship_stress_not_fragile": True,
        "inverted_not_dangerous": True,
    }
    if checks["survivorship_bias_high"]:
        warnings.append("Survivorship bias HIGH: manca membership storica point-in-time.")
    if not checks["point_in_time_membership_available"]:
        warnings.append("Non esiste ancora un universo S&P 500 storico point-in-time verificabile.")

    if not sensitivity.empty and "scenario_decision" in sensitivity.columns:
        failures = sensitivity[sensitivity["scenario_decision"].astype(str).str.contains("fails", case=False, na=False)]
        weak = sensitivity[sensitivity["scenario_decision"].astype(str).str.contains("weak", case=False, na=False)]
        checks["survivorship_stress_not_fragile"] = len(failures) == 0
        if len(failures):
            warnings.append(f"{len(failures)} survivorship stress scenario falliscono.")
        elif len(weak):
            warnings.append(f"{len(weak)} survivorship stress scenario diventano deboli.")

    inverted_return = model_value.get("inverted_return")
    champion_return = attribution.get("champion_total_return")
    if inverted_return is not None and champion_return:
        try:
            checks["inverted_not_dangerous"] = float(inverted_return) < 0.5 * float(champion_return)
        except Exception:
            checks["inverted_not_dangerous"] = False
    if not checks["inverted_not_dangerous"]:
        warnings.append("Inverted/bottom ranking performa troppo bene rispetto al champion.")

    model_judgment = str(model_value.get("judgment", "UNKNOWN"))
    if not checks["model_value_not_weak"]:
        warnings.append(f"Model value non abbastanza forte: {model_judgment}.")

    lagged_interp = str(lagged.get("interpretation", "UNKNOWN"))
    if lagged.get("lagged_1d_capture"):
        warnings.append(f"Lagged signal 1D capture={float(lagged['lagged_1d_capture']):.2%}, interpretazione={lagged_interp}.")
    if not checks["lagged_signal_explained"]:
        warnings.append(f"Lagged signal diagnosis non risolutiva: {lagged_interp}.")

    if not checks["model_value_not_weak"]:
        decision = "NO_GO_MODEL_VALUE_UNCLEAR"
    elif not checks["inverted_not_dangerous"]:
        decision = "INVALID_REQUIRES_BACKTEST_REWRITE"
    elif checks["survivorship_bias_high"] or not checks["point_in_time_membership_available"]:
        decision = "PAPER_TRADING_ONLY_WITH_STRONG_WARNINGS"
    elif not checks["survivorship_stress_not_fragile"]:
        decision = "NO_GO_SURVIVORSHIP_BIAS_BLOCKER"
    else:
        decision = "READY_FOR_POINT_IN_TIME_DATA_FIX"
    return decision, warnings, checks


def main() -> int:
    ensure_phase5_dirs()
    log_event("START Phase 5 GO/NO-GO", "risk_17_phase5_go_no_go.log")
    pit = read_json(PHASE5_ROOT / "audit" / "point_in_time_constituents_audit.json", {})
    model_value = read_json(PHASE5_ROOT / "audit" / "model_value_judgment.json", {})
    lagged = read_json(PHASE5_ROOT / "audit" / "lagged_signal_diagnosis.json", {})
    attribution = read_json(PHASE5_ROOT / "audit" / "signal_attribution_scores.json", {})
    sensitivity = read_csv(PHASE5_ROOT / "tables" / "survivorship_sensitivity_metrics.csv")
    decision, warnings, checks = decision_from_inputs(pit, model_value, lagged, attribution, sensitivity)

    summary = {
        "decision": decision,
        "checks": checks,
        "warnings": warnings,
        "point_in_time_available": bool(pit.get("point_in_time_available", False)),
        "survivorship_bias_risk": pit.get("survivorship_bias_risk", "UNKNOWN"),
        "model_value_judgment": model_value.get("judgment", "UNKNOWN"),
        "lagged_signal_interpretation": lagged.get("interpretation", "UNKNOWN"),
        "lagged_1d_capture": lagged.get("lagged_1d_capture"),
    }
    write_json(summary, PHASE5_ROOT / "audit" / "phase5_decision.json")
    pd.DataFrame([summary | {k: v for k, v in checks.items()}]).to_csv(
        PHASE5_ROOT / "tables" / "phase5_go_no_go_summary.csv", index=False
    )

    report = [
        "# Phase 5 GO / NO-GO Decision",
        "",
        f"Final decision: **{decision}**",
        "",
        "## Checks",
        "",
    ]
    for key, value in checks.items():
        report.append(f"- {key}: {value}")
    report += ["", "## Warnings", ""]
    if warnings:
        report.extend(f"- {w}" for w in warnings)
    else:
        report.append("- Nessun warning critico rilevato dagli output disponibili.")
    report += [
        "",
        "## Interpretation",
        "",
        "Questa decisione non autorizza trading reale. La Phase 5 valida o blocca il passaggio a paper trading controllato.",
        "Con survivorship bias HIGH non e consentito un GO pieno: serve prima una membership storica point-in-time.",
        "",
        "## Raw Decision JSON",
        "",
        "```json",
        json.dumps(summary, indent=2, default=str),
        "```",
    ]
    (PHASE5_ROOT / "reports" / "phase5_go_no_go.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE Phase 5 decision={decision}", "risk_17_phase5_go_no_go.log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
