#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
import threading
import time
from pathlib import Path

from download_utils import ROOT, ensure_dirs, log_event

PHASES = {
    "audit": "00_audit_existing_data.py",
    "market": "01_download_market_benchmarks.py",
    "sectors": "02_download_sector_etfs.py",
    "macro": "03_download_macro_fred.py",
    "treasury": "04_download_treasury_rates.py",
    "earnings": "05_download_earnings_dates.py",
    "sec": "06_download_sec_companyfacts.py",
    "breadth": "07_build_market_breadth.py",
}

ONLY_MAP = {
    "market": ["market"],
    "sectors": ["sectors"],
    "macro": ["macro", "treasury"],
    "earnings": ["earnings"],
    "sec": ["sec"],
    "breadth": ["breadth"],
}


def dashboard_loop(stop: threading.Event) -> None:
    try:
        from importlib.util import module_from_spec, spec_from_file_location
        spec = spec_from_file_location("download_dashboard", ROOT / "scripts" / "08_download_dashboard.py")
        if not spec or not spec.loader:
            return
        mod = module_from_spec(spec)
        spec.loader.exec_module(mod)
        while not stop.is_set():
            try:
                from rich.live import Live
                with Live(mod.render_rich_once(), refresh_per_second=1, screen=False) as live:
                    while not stop.is_set():
                        live.update(mod.render_rich_once())
                        time.sleep(1)
                return
            except ImportError:
                mod.render_plain()
                time.sleep(2)
    except Exception as exc:
        log_event(f"Dashboard disabled: {exc}", "orchestrator.log", "WARNING")


def run_script(name: str, args: argparse.Namespace) -> int:
    script = ROOT / "scripts" / PHASES[name]
    cmd = [sys.executable, str(script)]
    if name != "audit":
        cmd += ["--start-date", args.start_date]
        if args.force:
            cmd.append("--force")
        if args.dry_run:
            cmd.append("--dry-run")
        if args.max_workers:
            cmd += ["--max-workers", str(args.max_workers)]
    log_event(f"START phase {name}: {' '.join(cmd)}", "orchestrator.log")
    proc = subprocess.run(cmd, cwd=str(ROOT), check=False)
    if proc.returncode == 0:
        log_event(f"END phase {name}: ok", "orchestrator.log")
    else:
        log_event(f"END phase {name}: failed rc={proc.returncode}", "orchestrator.log", "ERROR")
    return proc.returncode


def main() -> None:
    parser = argparse.ArgumentParser(description="Run all missing-data downloads with resume and dashboard")
    parser.add_argument("--resume", action="store_true", default=True)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--only", choices=["market", "sectors", "macro", "earnings", "sec", "breadth"])
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--no-dashboard", action="store_true")
    parser.add_argument("--max-workers", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    ensure_dirs()
    phases = ["audit"] + (ONLY_MAP[args.only] if args.only else ["market", "sectors", "macro", "treasury", "earnings", "sec", "breadth"])
    stop = threading.Event()
    thread = None
    if not args.no_dashboard:
        thread = threading.Thread(target=dashboard_loop, args=(stop,), daemon=True)
        thread.start()
    failures = []
    try:
        for phase in phases:
            rc = run_script(phase, args)
            if rc:
                failures.append(phase)
    finally:
        stop.set()
        if thread:
            thread.join(timeout=3)
    if failures:
        raise SystemExit(f"Completed with failed phases: {', '.join(failures)}")
    print("Pipeline completed.")


if __name__ == "__main__":
    main()
