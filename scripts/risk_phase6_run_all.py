#!/usr/bin/env python3
from __future__ import annotations

import pandas as pd

from risk_phase6_utils import PHASE6_ROOT, compile_new_scripts, ensure_dirs, load_json, log, run_step


STEPS = [
    ("risk_25_universe_source_audit.py", "Universe source audit"),
    ("risk_26_build_point_in_time_universe.py", "Build point-in-time/proxy universe"),
    ("risk_27_survivorship_bias_impact_test.py", "Survivorship impact test"),
    ("risk_28_point_in_time_go_no_go.py", "Phase 6 GO/NO-GO"),
]


def main() -> int:
    ensure_dirs()
    log("=" * 72, "phase6_run_all.log")
    log("PHASE 6 - POINT-IN-TIME UNIVERSE FIX", "phase6_run_all.log")
    log("=" * 72, "phase6_run_all.log")
    rows = []
    ok_all = True
    for idx, (script, label) in enumerate(STEPS, 1):
        log(f"[{idx}/{len(STEPS)}] {label}...", "phase6_run_all.log")
        ok, elapsed, output = run_step(script)
        (PHASE6_ROOT / "logs" / f"{script.replace('.py','')}_runner_output.log").write_text(output, encoding="utf-8")
        rows.append({"step": idx, "script": script, "label": label, "status": "PASS" if ok else "FAIL", "elapsed_seconds": round(elapsed, 2)})
        tail = "\n".join(output.strip().splitlines()[-6:])
        if tail:
            log(tail, "phase6_run_all.log")
        log(f"[{idx}/{len(STEPS)}] {'PASS' if ok else 'FAIL'} in {elapsed:.1f}s", "phase6_run_all.log")
        if not ok and idx in {1, 2}:
            ok_all = False
            break
        ok_all = ok_all and ok
    compile_ok, compile_output = compile_new_scripts()
    (PHASE6_ROOT / "logs" / "phase6_py_compile.log").write_text(compile_output, encoding="utf-8")
    rows.append({"step": "compile", "script": "phase6_py_compile", "label": "py_compile", "status": "PASS" if compile_ok else "FAIL", "elapsed_seconds": None})
    pd.DataFrame(rows).to_csv(PHASE6_ROOT / "tables" / "phase6_run_summary.csv", index=False)
    decision = load_json(PHASE6_ROOT / "audit" / "phase6_go_no_go.json") if (PHASE6_ROOT / "audit" / "phase6_go_no_go.json").exists() else {}
    impact = load_json(PHASE6_ROOT / "audit" / "survivorship_impact_audit.json") if (PHASE6_ROOT / "audit" / "survivorship_impact_audit.json").exists() else {}
    log("-" * 72, "phase6_run_all.log")
    log(f"decision: {decision.get('decision', 'N/A')}", "phase6_run_all.log")
    log(f"true PIT available: {decision.get('true_point_in_time_available', 'N/A')}", "phase6_run_all.log")
    log(f"impact status: {impact.get('status', 'N/A')}", "phase6_run_all.log")
    log(f"py_compile: {'PASS' if compile_ok else 'FAIL'}", "phase6_run_all.log")
    log("dashboard: streamlit run scripts/risk_phase6_dashboard.py", "phase6_run_all.log")
    return 0 if ok_all and compile_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
