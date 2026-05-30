#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys
import time

from risk_model_utils import ROOT, RISK_ROOT, ensure_risk_dirs, log_event

PHASES = [
    ("audit", "risk_00_audit_existing_backtests.py"),
    ("backtest", "risk_01_backtest_risk_managed_strategies.py"),
    ("compare", "risk_02_compare_risk_strategies.py"),
    ("readiness", "risk_03_paper_trading_readiness_v2.py"),
]


def main() -> int:
    ensure_risk_dirs()
    started = time.time()
    log_path = RISK_ROOT / "logs" / "risk_run_all.log"
    log_event("START risk_run_all", log_path)
    for phase, script in PHASES:
        log_event(f"phase={phase} elapsed={time.time() - started:.1f}s", log_path)
        subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT, check=True)
    log_event(f"DONE risk_run_all elapsed={time.time() - started:.1f}s", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
