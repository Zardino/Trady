#!/usr/bin/env python3
from __future__ import annotations

import argparse

import yfinance as yf

from test10_config import TEST_ROOT, load_test10_config
from ticker_download_utils import atomic_write_parquet, date_range, ensure_test10_dirs, normalize_symbol, record_result, retry, should_skip, utc_now_iso


GROUPS = {
    "benchmarks": ("benchmark_symbols", "market_benchmarks"),
    "indices": ("index_symbols", "market_indices"),
    "volatility": ("volatility_symbols", "market_volatility"),
    "bonds": ("bond_symbols", "market_bonds"),
    "commodities": ("commodity_symbols", "market_commodities"),
}


def download_symbol(symbol: str, folder: str, group: str, start_date: str, force: bool, dry_run: bool) -> None:
    path = TEST_ROOT / "raw" / "market" / folder / f"{normalize_symbol(symbol)}.parquet"
    if dry_run:
        print(f"DRY_RUN {group} {symbol} -> {path}")
        return
    skip, reason, rows, first, last = should_skip(path, force)
    if skip:
        record_result(group, symbol, "yfinance", path, "skipped", rows, first, last, skipped_reason=reason, start_date=start_date)
        return
    df, attempts, error = retry(lambda: yf.download(symbol, start=start_date, auto_adjust=False, progress=False).reset_index())
    if df is None or df.empty:
        record_result(group, symbol, "yfinance", path, "failed", attempts=attempts, error=error or "empty", start_date=start_date)
        return
    if isinstance(df.columns, type(df.columns)) and getattr(df.columns, "nlevels", 1) > 1:
        df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
    if "Date" not in df.columns and "index" in df.columns:
        df = df.rename(columns={"index": "Date"})
    df["symbol"] = symbol
    df["source"] = "yfinance"
    df["downloaded_at"] = utc_now_iso()
    atomic_write_parquet(df, path)
    first, last = date_range(df)
    record_result(group, symbol, "yfinance", path, "success", len(df), first, last, attempts=attempts, start_date=start_date)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    ensure_test10_dirs()
    cfg = load_test10_config()
    for folder, (key, group) in GROUPS.items():
        for symbol in cfg.get(key, []):
            download_symbol(symbol, folder, group, args.start_date, args.force, args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
