#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from risk_phase5_utils import PHASE5_ROOT, compile_new_scripts, ensure_phase5_dirs, load_json, log_event, run_step


STEPS = [
    ("risk_12_point_in_time_constituents_audit.py", "Point-in-time constituents audit", False),
    ("risk_13_survivorship_sensitivity_test.py", "Survivorship sensitivity stress", False),
    ("risk_14_signal_attribution_analysis.py", "Signal attribution analysis", False),
    ("risk_15_lagged_signal_diagnosis.py", "Lagged signal diagnosis", False),
    ("risk_16_model_vs_regime_ablation.py", "Model vs regime ablation", False),
    ("risk_17_phase5_go_no_go.py", "Phase 5 GO/NO-GO decision", True),
]


def main() -> int:
    ensure_phase5_dirs()
    log_event("=" * 72, "risk_phase5_run_all.log")
    log_event("PHASE 5 - BIAS FIX & SIGNAL ATTRIBUTION", "risk_phase5_run_all.log")
    log_event("=" * 72, "risk_phase5_run_all.log")
    rows = []
    critical_failed = False
    for idx, (script, label, critical) in enumerate(STEPS, start=1):
        log_event(f"[{idx}/{len(STEPS)}] {label}...", "risk_phase5_run_all.log")
        ok, elapsed, output = run_step(script)
        status = "PASS" if ok else ("FAIL_CRITICAL" if critical else "WARNING")
        rows.append({"step": idx, "script": script, "label": label, "status": status, "elapsed_seconds": round(elapsed, 2)})
        log_path = PHASE5_ROOT / "logs" / f"{Path(script).stem}_runner_output.log"
        log_path.write_text(output, encoding="utf-8")
        tail = "\n".join(output.strip().splitlines()[-8:])
        if tail:
            log_event(tail, "risk_phase5_run_all.log")
        log_event(f"[{idx}/{len(STEPS)}] {status} in {elapsed:.1f}s", "risk_phase5_run_all.log")
        if critical and not ok:
            critical_failed = True

    compile_ok, compile_output = compile_new_scripts()
    rows.append(
        {
            "step": "compile",
            "script": "py_compile_phase5_scripts",
            "label": "py_compile on new Phase 5 scripts",
            "status": "PASS" if compile_ok else "FAIL",
            "elapsed_seconds": None,
        }
    )
    (PHASE5_ROOT / "logs" / "phase5_py_compile.log").write_text(compile_output, encoding="utf-8")
    pd.DataFrame(rows).to_csv(PHASE5_ROOT / "tables" / "phase5_run_summary.csv", index=False)

    decision_path = PHASE5_ROOT / "audit" / "phase5_decision.json"
    decision = "UNKNOWN"
    if decision_path.exists():
        decision = load_json(decision_path).get("decision", "UNKNOWN")
    log_event("-" * 72, "risk_phase5_run_all.log")
    log_event(f"FINAL DECISION: {decision}", "risk_phase5_run_all.log")
    log_event(f"py_compile: {'PASS' if compile_ok else 'FAIL'}", "risk_phase5_run_all.log")
    log_event("Main reports:", "risk_phase5_run_all.log")
    for rel in [
        "reports/point_in_time_constituents_audit.md",
        "reports/survivorship_sensitivity_report.md",
        "reports/signal_attribution_report.md",
        "reports/lagged_signal_diagnosis.md",
        "reports/model_vs_regime_ablation_report.md",
        "reports/phase5_go_no_go.md",
    ]:
        log_event(f"- {PHASE5_ROOT / rel}", "risk_phase5_run_all.log")
    if critical_failed or not compile_ok:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
