#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PHASES = [
    "model_exp_00_diagnose_fast_results.py",
    "model_exp_01_check_targets_and_features.py",
    "model_exp_02_train_baselines.py",
    "model_exp_03_train_ranking_variants.py",
    "model_exp_04_compare_experiments.py",
]


def main() -> int:
    for script in PHASES:
        cmd = [sys.executable, str(ROOT / "scripts" / script)]
        print("RUN", " ".join(cmd), flush=True)
        subprocess.run(cmd, cwd=ROOT, check=True)
    print("experiments completed", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
