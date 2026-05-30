#!/usr/bin/env python3
from __future__ import annotations

import pandas as pd

from risk_phase5_2_utils import PHASE5_2_ROOT, compile_new_scripts, ensure_dirs, load_json, log, run_step


STEPS = [
    ("risk_21_fixed_signal_attribution.py", "Fixed signal attribution"),
    ("risk_22_fixed_lagged_signal_diagnosis.py", "Fixed lagged signal diagnosis"),
    ("risk_23_fixed_model_vs_regime_ablation.py", "Fixed model vs regime ablation"),
    ("risk_24_phase5_2_go_no_go.py", "Phase 5.2 GO/NO-GO"),
]


def main() -> int:
    ensure_dirs()
    log("=" * 72, "risk_phase5_2_run_all.log")
    log("PHASE 5.2 - FIXED SIGNAL ATTRIBUTION RERUN", "risk_phase5_2_run_all.log")
    log("=" * 72, "risk_phase5_2_run_all.log")
    rows = []
    ok_all = True
    for idx, (script, label) in enumerate(STEPS, 1):
        log(f"[{idx}/{len(STEPS)}] {label}...", "risk_phase5_2_run_all.log")
        ok, elapsed, output = run_step(script)
        (PHASE5_2_ROOT / "logs" / f"{script.replace('.py','')}_runner_output.log").write_text(output, encoding="utf-8")
        rows.append({"step": idx, "script": script, "label": label, "status": "PASS" if ok else "FAIL", "elapsed_seconds": round(elapsed, 2)})
        tail = "\n".join(output.strip().splitlines()[-6:])
        if tail:
            log(tail, "risk_phase5_2_run_all.log")
        log(f"[{idx}/{len(STEPS)}] {'PASS' if ok else 'FAIL'} in {elapsed:.1f}s", "risk_phase5_2_run_all.log")
        ok_all = ok_all and ok
    compile_ok, compile_output = compile_new_scripts()
    (PHASE5_2_ROOT / "logs" / "phase5_2_py_compile.log").write_text(compile_output, encoding="utf-8")
    rows.append({"step": "compile", "script": "phase5_2_py_compile", "label": "py_compile", "status": "PASS" if compile_ok else "FAIL", "elapsed_seconds": None})
    pd.DataFrame(rows).to_csv(PHASE5_2_ROOT / "tables" / "phase5_2_run_summary.csv", index=False)
    decision = load_json(PHASE5_2_ROOT / "audit" / "phase5_2_decision.json") if (PHASE5_2_ROOT / "audit" / "phase5_2_decision.json").exists() else {}
    model = load_json(PHASE5_2_ROOT / "audit" / "fixed_model_value_judgment.json") if (PHASE5_2_ROOT / "audit" / "fixed_model_value_judgment.json").exists() else {}
    lag = load_json(PHASE5_2_ROOT / "audit" / "fixed_lagged_signal_diagnosis.json") if (PHASE5_2_ROOT / "audit" / "fixed_lagged_signal_diagnosis.json").exists() else {}
    log("-" * 72, "risk_phase5_2_run_all.log")
    log(f"official champion baseline: {decision.get('official_champion_return', 'N/A')}", "risk_phase5_2_run_all.log")
    log(f"model value judgment: {model.get('judgment', 'N/A')}", "risk_phase5_2_run_all.log")
    log(f"lagged signal diagnosis: {lag.get('interpretation', 'N/A')}", "risk_phase5_2_run_all.log")
    log(f"decision: {decision.get('decision', 'N/A')}", "risk_phase5_2_run_all.log")
    log(f"py_compile: {'PASS' if compile_ok else 'FAIL'}", "risk_phase5_2_run_all.log")
    log("dashboard: streamlit run scripts/risk_phase5_2_dashboard.py", "risk_phase5_2_run_all.log")
    return 0 if ok_all and compile_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
