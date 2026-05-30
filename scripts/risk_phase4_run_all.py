#!/usr/bin/env python3
from __future__ import annotations

import json
import time

import pandas as pd

from risk_phase4_utils import PHASE4_ROOT, compile_new_scripts, ensure_phase4_dirs, run_step


STEPS = [
    ("Anti-leakage audit", "risk_07_anti_leakage_audit.py", False),
    ("Walk-forward robustness", "risk_08_walkforward_robustness.py", False),
    ("Slippage & commissions stress", "risk_09_slippage_commissions_stress.py", False),
    ("Survivorship bias report", "risk_10_survivorship_bias_report.py", False),
    ("GO / NO GO paper trading decision", "risk_11_go_no_go_paper_trading.py", True),
]


def main() -> int:
    ensure_phase4_dirs()
    print("=" * 60)
    print("PHASE 4 - ANTI-LEAKAGE & ROBUSTNESS VALIDATION")
    print("=" * 60)
    results = []
    started_all = time.time()
    for idx, (name, script, critical) in enumerate(STEPS, start=1):
        print(f"\n[{idx}/5] {name}...")
        ok, elapsed, output = run_step(script)
        status = "PASS" if ok else ("FAIL" if critical else "WARNING")
        if ok and script == "risk_07_anti_leakage_audit.py":
            audit_path = PHASE4_ROOT / "audit" / "anti_leakage_audit.json"
            if audit_path.exists():
                status = json.loads(audit_path.read_text(encoding="utf-8")).get("status", status)
        if ok and script == "risk_10_survivorship_bias_report.py":
            audit_path = PHASE4_ROOT / "audit" / "survivorship_bias_audit.json"
            if audit_path.exists() and json.loads(audit_path.read_text(encoding="utf-8")).get("risk") == "HIGH":
                status = "WARNING"
        print(status)
        if output.strip():
            print(output[-3000:])
        results.append({"step": name, "script": script, "status": status, "elapsed_seconds": round(elapsed, 2)})
        if not ok and critical:
            print("Critical step failed; stopping.")
            break
    print("\n[compile] py_compile new Phase 4 scripts...")
    compile_ok, compile_output = compile_new_scripts()
    print("PASS" if compile_ok else "FAIL")
    if compile_output.strip():
        print(compile_output)
    results.append({"step": "py_compile", "script": "new_phase4_scripts", "status": "PASS" if compile_ok else "FAIL", "elapsed_seconds": None})
    result_df = pd.DataFrame(results)
    result_df.to_csv(PHASE4_ROOT / "tables" / "phase4_run_summary.csv", index=False)
    decision_path = PHASE4_ROOT / "audit" / "go_no_go_decision.json"
    decision = "UNAVAILABLE"
    if decision_path.exists():
        decision = json.loads(decision_path.read_text(encoding="utf-8")).get("decision", "UNAVAILABLE")
    print("\n" + "=" * 60)
    print(f"FINAL DECISION: {decision}")
    print(f"Total elapsed: {time.time() - started_all:.1f}s")
    print("Reports:")
    print(f"- {PHASE4_ROOT / 'reports' / 'anti_leakage_report.md'}")
    print(f"- {PHASE4_ROOT / 'reports' / 'walkforward_robustness_report.md'}")
    print(f"- {PHASE4_ROOT / 'reports' / 'slippage_commissions_report.md'}")
    print(f"- {PHASE4_ROOT / 'reports' / 'survivorship_bias_report.md'}")
    print(f"- {PHASE4_ROOT / 'reports' / 'go_no_go_paper_trading.md'}")
    print("=" * 60)
    return 0 if compile_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
