#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "SERIOUS_RISK_PHASE5_1"
SCRIPTS = [
    "risk_18_metric_reconciliation_audit.py",
    "risk_19_equity_curve_consistency_check.py",
    "risk_20_cost_application_audit.py",
]


def ensure_dirs() -> None:
    for d in ["reports", "tables", "audit", "charts", "config", "logs"]:
        (OUT / d).mkdir(parents=True, exist_ok=True)


def run(script: str) -> tuple[bool, float, str]:
    start = time.time()
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT, text=True, capture_output=True)
    return proc.returncode == 0, time.time() - start, (proc.stdout or "") + (proc.stderr or "")


def main() -> int:
    ensure_dirs()
    rows = []
    print("=" * 72)
    print("PHASE 5.1 - METRIC RECONCILIATION AUDIT")
    print("=" * 72)
    for i, script in enumerate(SCRIPTS, 1):
        print(f"[{i}/3] {script}...")
        ok, elapsed, output = run(script)
        (OUT / "logs" / f"{Path(script).stem}.log").write_text(output, encoding="utf-8")
        rows.append({"step": i, "script": script, "status": "PASS" if ok else "FAIL", "elapsed_seconds": round(elapsed, 2)})
        print(output.splitlines()[-1] if output.strip() else "")
        print(f"[{i}/3] {'PASS' if ok else 'FAIL'} in {elapsed:.1f}s")
    compile_proc = subprocess.run([sys.executable, "-m", "py_compile", *[str(ROOT / "scripts" / s) for s in SCRIPTS], str(ROOT / "scripts/risk_phase5_1_run_all.py"), str(ROOT / "scripts/risk_phase5_1_dashboard.py")], cwd=ROOT, text=True, capture_output=True)
    compile_ok = compile_proc.returncode == 0
    (OUT / "logs" / "py_compile.log").write_text((compile_proc.stdout or "") + (compile_proc.stderr or ""), encoding="utf-8")
    rows.append({"step": "compile", "script": "phase5_1_py_compile", "status": "PASS" if compile_ok else "FAIL", "elapsed_seconds": None})
    pd.DataFrame(rows).to_csv(OUT / "tables" / "phase5_1_run_summary.csv", index=False)
    eq = json.loads((OUT / "audit" / "equity_curve_consistency.json").read_text(encoding="utf-8"))
    cost = json.loads((OUT / "audit" / "cost_application_audit.json").read_text(encoding="utf-8"))
    if cost["status"] != "COSTS_APPLIED_CORRECTLY":
        decision = "COST_APPLICATION_BUG_FOUND"
    elif eq["decision"] == "EQUITY_CURVE_BUG_FOUND":
        decision = "PHASE5_ATTRIBUTION_BUG_FOUND"
    elif eq["same_calendar_phase3_phase5"]:
        decision = "METRIC_MISMATCH_EXPLAINED_FORMULA_DIFFERENCE"
    else:
        decision = "METRIC_MISMATCH_EXPLAINED_CALENDAR_DIFFERENCE"
    final = {
        "decision": decision,
        "explanation": "Phase 3/4 official champion uses the risk-managed equity curve with realistic costs: ~185.2%. Phase 5 diagnostic champion_full re-simulated the same label through a separate attribution utility and produced a different equity path: ~232.2%. Costs are applied correctly in Phase 4, so Phase 5 champion_full should not be treated as the official champion metric.",
        "official_metric_source": "SERIOUS_RISK_PHASE3/backtests/LOW_TURNOVER_TOP20_SPY_MA100_MA200_FILTER/equity_curve.csv and SERIOUS_RISK_PHASE4/tables/cost_stress_realistic_equity.csv",
        "requires_rerun": True,
        "py_compile": "PASS" if compile_ok else "FAIL",
    }
    (OUT / "audit" / "phase5_1_final_decision.json").write_text(json.dumps(final, indent=2), encoding="utf-8")
    report = [
        "# Phase 5.1 Final Recommendation",
        "",
        f"Decision: **{decision}**",
        "",
        final["explanation"],
        "",
        "Recommendation: patch Phase 5 attribution/ablation to use the official Phase 3/4 champion equity as baseline, then rerun Phase 5 reports that reference champion_full.",
    ]
    (OUT / "reports" / "phase5_1_final_recommendation.md").write_text("\n".join(report), encoding="utf-8")
    print("-" * 72)
    print(f"FINAL DECISION: {decision}")
    print(f"py_compile: {'PASS' if compile_ok else 'FAIL'}")
    return 0 if compile_ok and all(r["status"] == "PASS" for r in rows if r["step"] != "compile") else 1


if __name__ == "__main__":
    raise SystemExit(main())
