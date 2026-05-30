#!/usr/bin/env python3
from __future__ import annotations

import argparse

import yfinance as yf

from test10_config import TEST_ROOT, load_test10_config
from ticker_download_utils import atomic_write_parquet, date_range, ensure_test10_dirs, record_result, retry, should_skip, utc_now_iso


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    ensure_test10_dirs()
    for symbol in load_test10_config().get("sector_etfs", []):
        path = TEST_ROOT / "raw" / "sectors" / "etfs" / f"{symbol}.parquet"
        if args.dry_run:
            print(f"DRY_RUN sector {symbol} -> {path}")
            continue
        skip, reason, rows, first, last = should_skip(path, args.force)
        if skip:
            record_result("sector_etfs", symbol, "yfinance", path, "skipped", rows, first, last, skipped_reason=reason, start_date=args.start_date)
            continue
        df, attempts, error = retry(lambda: yf.download(symbol, start=args.start_date, auto_adjust=False, progress=False).reset_index())
        if df is None or df.empty:
            record_result("sector_etfs", symbol, "yfinance", path, "failed", attempts=attempts, error=error or "empty", start_date=args.start_date)
            continue
        if getattr(df.columns, "nlevels", 1) > 1:
            df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
        if "Date" not in df.columns and "index" in df.columns:
            df = df.rename(columns={"index": "Date"})
        df["symbol"] = symbol
        df["source"] = "yfinance"
        df["downloaded_at"] = utc_now_iso()
        atomic_write_parquet(df, path)
        first, last = date_range(df)
        record_result("sector_etfs", symbol, "yfinance", path, "success", len(df), first, last, attempts=attempts, start_date=args.start_date)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
