#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
import time

from classifier_signal_builder import MODEL_ROOT, ROOT, ensure_dirs, log_event, tail_file

PHASES = [
    ("train", "classifier_00_train.py"),
    ("eval", "classifier_01_evaluate.py"),
    ("forward", "classifier_02_generate_forward_signals.py"),
    ("health", "classifier_03_health_check.py"),
]


def run_phase(phase: str, script: str, mode: str) -> None:
    cmd = [sys.executable, str(ROOT / "scripts" / script), "--mode", mode]
    log_event("RUN " + " ".join(cmd), MODEL_ROOT / "logs" / f"classifier_run_all_{mode}.log")
    try:
        subprocess.run(cmd, cwd=ROOT, check=True)
    except subprocess.CalledProcessError:
        phase_log = MODEL_ROOT / "logs" / f"{phase}_{mode}.log"
        print(f"FASE FALLITA: {phase}", file=sys.stderr)
        print(tail_file(phase_log, 60), file=sys.stderr)
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["smoke", "fast", "full"], required=True)
    parser.add_argument("--skip-train", action="store_true")
    parser.add_argument("--skip-eval", action="store_true")
    parser.add_argument("--skip-forward", action="store_true")
    parser.add_argument("--skip-health", action="store_true")
    args = parser.parse_args()
    ensure_dirs(args.mode)
    started = time.time()
    log_path = MODEL_ROOT / "logs" / f"classifier_run_all_{args.mode}.log"
    log_event(f"START classifier_run_all mode={args.mode}", log_path)
    for phase, script in PHASES:
        if getattr(args, f"skip_{phase}"):
            log_event(f"SKIP phase={phase}", log_path)
            continue
        log_event(f"phase={phase} elapsed={time.time() - started:.1f}s", log_path)
        run_phase(phase, script, args.mode)
    log_event(f"DONE classifier_run_all mode={args.mode} elapsed={time.time() - started:.1f}s", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
