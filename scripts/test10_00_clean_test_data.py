#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from test10_config import ROOT, TEST_ROOT, parse_tickers
from ticker_download_utils import ensure_test10_dirs, move_to_backup


def planned_paths(tickers: list[str]) -> list[Path]:
    paths: list[Path] = []
    if TEST_ROOT.exists():
        paths.append(TEST_ROOT)
    for ticker in tickers:
        equity_dir = ROOT / "AZIONI" / ticker
        if equity_dir.exists():
            paths.append(equity_dir)
        paths.extend([
            ROOT / "DATI_AGGIUNTIVI" / "earnings" / f"{ticker}_earnings_dates.parquet",
            ROOT / "DATI_AGGIUNTIVI" / "earnings" / f"{ticker}_filing_dates_proxy.parquet",
            ROOT / "DATI_AGGIUNTIVI" / "sec" / "submissions" / f"{ticker}_submissions.json",
            ROOT / "DATI_AGGIUNTIVI" / "sec" / "companyfacts" / f"{ticker}_companyfacts.json",
        ])
    return [p for p in paths if p.exists()]


def main() -> int:
    parser = argparse.ArgumentParser(description="Pulizia controllata TEST_10_TICKER con backup.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--execute", action="store_true")
    parser.add_argument("--tickers", default=None)
    args = parser.parse_args()

    tickers = parse_tickers(args.tickers)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_root = ROOT / "_BACKUP_TEST_10_TICKER" / stamp
    paths = planned_paths(tickers)

    print(f"Tickers test: {', '.join(tickers)}")
    print(f"Backup target: {backup_root}")
    if not paths:
        print("Nessun file/cartella esistente da spostare.")
    for path in paths:
        target = backup_root / path.relative_to(ROOT)
        action = "WOULD_MOVE" if args.dry_run else "MOVED"
        if args.execute:
            move_to_backup(path, backup_root)
        print(f"{action} {path} -> {target}")

    if args.execute:
        ensure_test10_dirs()
        print(f"Struttura pulita creata in {TEST_ROOT}")
    else:
        print("Dry-run completata: nessun file e' stato spostato.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
