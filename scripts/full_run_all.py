#!/usr/bin/env python3
from __future__ import annotations

import argparse
from contextlib import nullcontext
import os
from pathlib import Path
import subprocess
import sys
import time

import pandas as pd

from full_data_utils import FULL_ROOT, ROOT, batch_name, ensure_dirs, load_env, log_event

try:
    from rich.live import Live
    from rich.panel import Panel
    from rich.table import Table
    RICH_AVAILABLE = True
except Exception:
    Live = None
    Panel = None
    Table = None
    RICH_AVAILABLE = False


PHASES = [
    ("prepare", "full_00_prepare_full_dataset.py", {}),
    ("universe", "full_01_fetch_universe.py", {}),
    ("market", "full_03_download_market_context.py", {}),
    ("sectors", "full_04_download_sector_etfs.py", {}),
    ("macro", "full_05_download_macro_fred.py", {"skip_flag": "skip_fred"}),
    ("treasury", "full_06_build_treasury_curve.py", {"skip_flag": "skip_fred"}),
    ("equity", "full_02_download_equity_data.py", {}),
    ("earnings", "full_07_download_earnings.py", {"skip_flag": "skip_earnings"}),
    ("sec", "full_08_download_sec_data.py", {"skip_flag": "skip_sec"}),
    ("breadth", "full_09_build_breadth.py", {}),
    ("validate", "full_10_validate_raw_data.py", {"derived": True}),
    ("combined", "full_11_build_combined_dataset.py", {"derived": True}),
    ("targets", "full_12_create_targets.py", {"derived": True}),
    ("features", "full_13_create_features.py", {"derived": True}),
    ("splits", "full_14_create_time_splits.py", {"derived": True}),
    ("health", "full_15_final_health_check.py", {"derived": True}),
]


def tail_log(path: Path, lines: int = 8) -> list[str]:
    if not path.exists():
        return []
    content = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    return content[-lines:]


def manifest_status_counts() -> dict[str, int]:
    path = FULL_ROOT / "manifests" / "download_manifest.csv"
    if not path.exists():
        return {}
    try:
        df = pd.read_csv(path, usecols=["status"])
    except Exception:
        return {}
    return {str(k): int(v) for k, v in df["status"].value_counts(dropna=False).to_dict().items()}


def make_dashboard(state: dict[str, object]):
    elapsed = time.time() - float(state["started"])
    phase_idx = int(state["phase_idx"])
    total = int(state["total_phases"])
    width = 32
    done = max(0, min(width, int(width * phase_idx / max(total, 1))))
    bar = "[" + "#" * done + "-" * (width - done) + "]"
    counts = manifest_status_counts()
    logs = tail_log(FULL_ROOT / "logs" / "full_pipeline.log")

    if not RICH_AVAILABLE:
        return None

    table = Table.grid(expand=True)
    table.add_column(justify="left")
    table.add_column(justify="left")
    table.add_row("Batch", str(state.get("batch", "")))
    table.add_row("Fase corrente", f"{state.get('phase', '')} ({phase_idx}/{total})")
    table.add_row("Script", str(state.get("script", "")))
    table.add_row("Progress", bar)
    table.add_row("Elapsed", f"{elapsed:.1f}s")
    table.add_row(
        "Manifest",
        f"success={counts.get('success', 0)} failed={counts.get('failed', 0)} skipped={counts.get('skipped', 0)}",
    )
    table.add_row("Ultimi log", "\n".join(logs[-6:]) if logs else "nessun log")
    return Panel(table, title="FULL_DATASET terminal dashboard", border_style="cyan")


def refresh_dashboard(live, state: dict[str, object]) -> None:
    if live is not None and RICH_AVAILABLE:
        live.update(make_dashboard(state))


def run_phase(script: str, args: list[str], state: dict[str, object], live=None) -> None:
    cmd = [sys.executable, str(ROOT / "scripts" / script)] + args
    log_event("RUN " + " ".join(cmd))
    state["script"] = script
    refresh_dashboard(live, state)
    process = subprocess.Popen(cmd, cwd=ROOT)
    while process.poll() is None:
        refresh_dashboard(live, state)
        time.sleep(1)
    refresh_dashboard(live, state)
    if process.returncode:
        raise subprocess.CalledProcessError(process.returncode, cmd)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--max-tickers", type=int)
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--skip-fred", action="store_true")
    parser.add_argument("--skip-sec", action="store_true")
    parser.add_argument("--skip-earnings", action="store_true")
    parser.add_argument("--no-dashboard", action="store_true")
    args = parser.parse_args()
    ensure_dirs()
    load_env()
    if not args.skip_fred and not args.dry_run and not os.environ.get("FRED_API_KEY"):
        raise SystemExit("FRED_API_KEY mancante: aggiungi FRED_API_KEY=... in .env oppure rilancia con --skip-fred.")
    if not args.skip_sec and not args.dry_run and not os.environ.get("SEC_USER_AGENT"):
        raise SystemExit("SEC_USER_AGENT mancante: aggiungi SEC_USER_AGENT=PaperBot/1.0 tuaemail@example.com in .env oppure rilancia con --skip-sec.")

    shared = ["--start-date", args.start_date, "--batch-size", str(args.batch_size)]
    if args.max_tickers:
        shared += ["--max-tickers", str(args.max_tickers)]
    if args.force:
        shared.append("--force")
    if args.dry_run:
        shared.append("--dry-run")

    started = time.time()
    bname = batch_name(args.max_tickers, args.batch_size)
    dashboard_enabled = not args.no_dashboard and RICH_AVAILABLE
    state = {
        "started": started,
        "batch": bname,
        "phase": "init",
        "script": "",
        "phase_idx": 0,
        "total_phases": len(PHASES),
    }
    live_context = Live(make_dashboard(state), refresh_per_second=2, transient=False) if dashboard_enabled else nullcontext(None)
    log_event(f"FULL pipeline start batch={bname} dry_run={args.dry_run}")
    with live_context as live:
        for idx, (phase, script, meta) in enumerate(PHASES, start=1):
            state["phase_idx"] = idx
            state["phase"] = phase
            if meta.get("skip_flag") and getattr(args, meta["skip_flag"]):
                log_event(f"SKIP phase={phase}")
                refresh_dashboard(live, state)
                continue
            if args.dry_run and meta.get("derived"):
                log_event(f"DRY_RUN would run derived phase={phase}")
                refresh_dashboard(live, state)
                continue
            log_event(f"phase {idx}/{len(PHASES)} current={phase} elapsed={time.time() - started:.1f}s")
            phase_args = shared if script not in {"full_00_prepare_full_dataset.py", "full_12_create_targets.py", "full_13_create_features.py", "full_14_create_time_splits.py", "full_15_final_health_check.py"} else []
            if args.dry_run and script == "full_00_prepare_full_dataset.py":
                phase_args = []
            run_phase(script, phase_args, state, live)
    log_event(f"FULL pipeline done batch={bname} elapsed={time.time() - started:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
