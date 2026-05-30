#!/usr/bin/env python3
from __future__ import annotations

import pandas as pd

from risk_phase6b_utils import PHASE6B_ROOT, compile_new_scripts, ensure_dirs, load_json, log, run_step


STEPS = [
    ("risk_29_free_pit_source_collector.py", "Free PIT source collector"),
    ("risk_30_free_pit_source_normalizer.py", "Free PIT source normalizer"),
    ("risk_31_free_pit_cross_source_audit.py", "Cross-source audit"),
    ("risk_32_build_free_point_in_time_universe.py", "Build free PIT universe"),
    ("risk_33_rerun_phase6_with_free_pit.py", "Rerun Phase 6 with free PIT"),
    ("risk_34_phase6b_free_pit_go_no_go.py", "Phase 6B GO/NO-GO"),
]


def main() -> int:
    ensure_dirs()
    log("=" * 72, "phase6b_run_all.log")
    log("PHASE 6B - FREE POINT-IN-TIME DATA RECOVERY", "phase6b_run_all.log")
    log("=" * 72, "phase6b_run_all.log")
    rows = []
    ok_all = True
    for idx, (script, label) in enumerate(STEPS, 1):
        log(f"[{idx}/{len(STEPS)}] {label}...", "phase6b_run_all.log")
        ok, elapsed, output = run_step(script)
        (PHASE6B_ROOT / "logs" / f"{script.replace('.py','')}_runner_output.log").write_text(output, encoding="utf-8")
        rows.append({"step": idx, "script": script, "label": label, "status": "PASS" if ok else "FAIL", "elapsed_seconds": round(elapsed, 2)})
        tail = "\n".join(output.strip().splitlines()[-8:])
        if tail:
            log(tail, "phase6b_run_all.log")
        log(f"[{idx}/{len(STEPS)}] {'PASS' if ok else 'FAIL'} in {elapsed:.1f}s", "phase6b_run_all.log")
        ok_all = ok_all and ok
        if not ok and idx <= 2:
            break
    compile_ok, compile_output = compile_new_scripts()
    (PHASE6B_ROOT / "logs" / "phase6b_py_compile.log").write_text(compile_output, encoding="utf-8")
    rows.append({"step": "compile", "script": "phase6b_py_compile", "label": "py_compile", "status": "PASS" if compile_ok else "FAIL", "elapsed_seconds": None})
    pd.DataFrame(rows).to_csv(PHASE6B_ROOT / "tables" / "phase6b_run_summary.csv", index=False)
    decision = load_json(PHASE6B_ROOT / "audit" / "phase6b_go_no_go.json") if (PHASE6B_ROOT / "audit" / "phase6b_go_no_go.json").exists() else {}
    cross = load_json(PHASE6B_ROOT / "audit" / "cross_source_audit.json") if (PHASE6B_ROOT / "audit" / "cross_source_audit.json").exists() else {}
    log("-" * 72, "phase6b_run_all.log")
    log(f"sources/cross decision: {cross.get('decision', 'N/A')}", "phase6b_run_all.log")
    log(f"final decision: {decision.get('decision', 'N/A')}", "phase6b_run_all.log")
    log(f"free PIT return: {decision.get('free_pit_return', 'N/A')}", "phase6b_run_all.log")
    log(f"py_compile: {'PASS' if compile_ok else 'FAIL'}", "phase6b_run_all.log")
    log("dashboard: streamlit run scripts/risk_phase6b_dashboard.py", "phase6b_run_all.log")
    return 0 if ok_all and compile_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
