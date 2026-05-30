#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from test10_config import ROOT
from ticker_download_utils import load_env


def run(script: str, extra: list[str]) -> None:
    cmd = [sys.executable, str(ROOT / "scripts" / script)] + extra
    print("RUN " + " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--tickers")
    parser.add_argument("--skip-clean", action="store_true")
    parser.add_argument("--skip-fred", action="store_true")
    parser.add_argument("--skip-sec", action="store_true")
    parser.add_argument("--skip-earnings", action="store_true")
    parser.add_argument("--no-dashboard", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    load_env()
    common = ["--start-date", args.start_date]
    if args.force:
        common.append("--force")
    ticker_arg = ["--tickers", args.tickers] if args.tickers else []
    dry = ["--dry-run"] if args.dry_run else []

    if not args.skip_clean:
        run("test10_00_clean_test_data.py", ["--dry-run"] if args.dry_run else ["--execute"] + ticker_arg)
    run("test10_01_download_equity_data.py", common + ticker_arg + dry)
    run("test10_02_download_market_context.py", common + dry + (["--force"] if args.force else []))
    run("test10_03_download_sector_etfs.py", common + dry + (["--force"] if args.force else []))
    if args.skip_fred:
        print("SKIP FRED requested")
    elif not os.environ.get("FRED_API_KEY"):
        raise SystemExit("FRED_API_KEY mancante: rilancia con --skip-fred oppure aggiungila a .env.")
    else:
        run("test10_04_download_macro_fred.py", common + dry + (["--force"] if args.force else []))
        run("test10_05_build_treasury_curve.py", common + dry)
    if args.skip_earnings:
        print("SKIP earnings requested")
    else:
        run("test10_06_download_earnings.py", common + ticker_arg + dry + (["--force"] if args.force else []))
    if args.skip_sec:
        print("SKIP SEC requested")
    elif not os.environ.get("SEC_USER_AGENT"):
        raise SystemExit("SEC_USER_AGENT mancante: rilancia con --skip-sec oppure aggiungilo a .env.")
    else:
        run("test10_07_download_sec_data.py", common + ticker_arg + dry + (["--force"] if args.force else []))
    run("test10_08_build_breadth.py", common + ticker_arg + dry)
    if args.dry_run:
        print("Dry-run runner completata: non costruisco dataset derivati senza raw dati.")
        return 0
    run("test10_09_validate_raw_data.py", ticker_arg)
    run("test10_10_build_combined_dataset.py", ticker_arg)
    run("test10_11_create_targets.py", [])
    run("test10_12_create_features.py", [])
    run("test10_13_create_time_splits.py", [])
    run("test10_14_final_health_check.py", [])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
