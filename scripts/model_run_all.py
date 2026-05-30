#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

from model_signal_builder import MODEL_ROOT, ROOT, ensure_model_dirs, log_event, tail_file


PHASES = [
    ("train", "model_00_train_signal_engine.py", "train"),
    ("eval", "model_01_evaluate_signal_engine.py", "eval"),
    ("forward", "model_02_generate_forward_signals.py", "forward"),
    ("health", "model_03_model_health_check.py", "health"),
]


def run_phase(phase: str, script: str, mode: str) -> None:
    cmd = [sys.executable, str(ROOT / "scripts" / script), "--mode", mode]
    phase_log = MODEL_ROOT / "logs" / f"{phase}_{mode}.log"
    log_event("RUN " + " ".join(cmd), MODEL_ROOT / "logs" / f"model_run_all_{mode}.log")
    try:
        subprocess.run(cmd, cwd=ROOT, check=True)
    except subprocess.CalledProcessError as exc:
        print(f"FASE FALLITA: {phase}", file=sys.stderr)
        print("Ultime righe log:", file=sys.stderr)
        print(tail_file(phase_log, 40), file=sys.stderr)
        print("Causa probabile: controlla dipendenze, file input, target/feature o memoria disponibile.", file=sys.stderr)
        print("Proposta correzione: risolvi l'errore sopra e rilancia lo stesso comando con la stessa mode.", file=sys.stderr)
        raise exc


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["smoke", "fast", "full"], required=True)
    parser.add_argument("--skip-train", action="store_true")
    parser.add_argument("--skip-eval", action="store_true")
    parser.add_argument("--skip-forward", action="store_true")
    parser.add_argument("--skip-health", action="store_true")
    args = parser.parse_args()
    ensure_model_dirs(args.mode)
    started = time.time()
    log_path = MODEL_ROOT / "logs" / f"model_run_all_{args.mode}.log"
    log_event(f"START model_run_all mode={args.mode}", log_path)
    for phase, script, skip_name in PHASES:
        if getattr(args, f"skip_{skip_name}"):
            log_event(f"SKIP phase={phase}", log_path)
            continue
        log_event(f"phase={phase} elapsed={time.time() - started:.1f}s", log_path)
        run_phase(phase, script, args.mode)
    log_event(f"DONE model_run_all mode={args.mode} elapsed={time.time() - started:.1f}s", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
