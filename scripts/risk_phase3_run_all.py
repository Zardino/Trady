#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RISK3_ROOT = ROOT / "SERIOUS_RISK_PHASE3"

PHASES = [
    ("regime_backtests", "risk_04_regime_filtered_strategies.py"),
    ("compare", "risk_05_compare_regime_strategies.py"),
    ("readiness", "risk_06_readiness_v3.py"),
]


def log(message: str) -> None:
    RISK3_ROOT.mkdir(parents=True, exist_ok=True)
    (RISK3_ROOT / "logs").mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now(timezone.utc).replace(microsecond=0).isoformat()} {message}"
    with (RISK3_ROOT / "logs" / "risk_phase3_run_all.log").open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def main() -> int:
    started = time.time()
    log("START risk_phase3_run_all")
    for phase, script in PHASES:
        log(f"phase={phase} elapsed={time.time() - started:.1f}s")
        subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT, check=True)
    log(f"DONE risk_phase3_run_all elapsed={time.time() - started:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
