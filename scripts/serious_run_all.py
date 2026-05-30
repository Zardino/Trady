#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
import time

from serious_model_utils import ROOT, SERIOUS_ROOT, ensure_serious_dirs, log_event, tail_file

PHASES = [
    ("audit", "serious_00_audit_current_model.py"),
    ("train", "serious_01_train_candidate_models.py"),
    ("select", "serious_02_select_champion_model.py"),
    ("signals", "serious_03_generate_champion_signals.py"),
    ("backtest", "serious_04_backtest_engine.py"),
    ("compare", "serious_05_compare_backtests.py"),
    ("readiness", "serious_06_paper_trading_readiness.py"),
]


def run_phase(phase: str, script: str, mode: str) -> None:
    cmd = [sys.executable, str(ROOT / "scripts" / script)]
    if script == "serious_01_train_candidate_models.py":
        cmd.extend(["--mode", mode])
    log_event("RUN " + " ".join(cmd), SERIOUS_ROOT / "logs" / "serious_run_all.log")
    try:
        subprocess.run(cmd, cwd=ROOT, check=True)
    except subprocess.CalledProcessError:
        print(f"FASE FALLITA: {phase}", file=sys.stderr)
        print(tail_file(SERIOUS_ROOT / "logs" / f"{script.replace('.py', '')}.log", 80), file=sys.stderr)
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["fast", "full-candidate"], default="fast")
    parser.add_argument("--skip-train", action="store_true")
    parser.add_argument("--skip-backtest", action="store_true")
    parser.add_argument("--skip-dashboard", action="store_true")
    parser.add_argument("--no-dashboard", action="store_true")
    args = parser.parse_args()
    if args.mode != "fast":
        raise SystemExit("full-candidate non viene eseguito in questa fase. Usa --mode fast.")
    ensure_serious_dirs()
    started = time.time()
    log_path = SERIOUS_ROOT / "logs" / "serious_run_all.log"
    log_event(f"START serious_run_all mode={args.mode}", log_path)
    for phase, script in PHASES:
        if phase == "train" and args.skip_train:
            log_event("SKIP train", log_path)
            continue
        if phase in {"backtest", "compare", "readiness"} and args.skip_backtest:
            log_event(f"SKIP {phase}", log_path)
            continue
        log_event(f"phase={phase} elapsed={time.time() - started:.1f}s", log_path)
        run_phase(phase, script, args.mode)
    log_event(f"DONE serious_run_all elapsed={time.time() - started:.1f}s", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
