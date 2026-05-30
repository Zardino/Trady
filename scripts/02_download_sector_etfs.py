#!/usr/bin/env python3
from __future__ import annotations

import pandas as pd
import yfinance as yf

from download_utils import (
    DATA_ROOT,
    RateLimiter,
    atomic_write_parquet,
    date_range_from_df,
    load_config,
    log_event,
    parse_common_args,
    retry_with_backoff,
    should_skip_existing_file,
    update_manifest,
    utc_now_iso,
)

SECTOR_ETFS = {
    "XLK": "technology",
    "XLF": "financials",
    "XLV": "healthcare",
    "XLY": "consumer_discretionary",
    "XLI": "industrials",
    "XLE": "energy",
    "XLP": "consumer_staples",
    "XLU": "utilities",
    "XLB": "materials",
    "XLRE": "real_estate",
    "XLC": "communication_services",
}


def fetch(symbol: str, start_date: str, end_date: str | None) -> pd.DataFrame:
    df = yf.download(symbol, start=start_date, end=end_date, progress=False, auto_adjust=False, actions=True, threads=False)
    if df.empty:
        return df
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [c[0] for c in df.columns]
    df = df.reset_index()
    if "Date" not in df.columns and "index" in df.columns:
        df = df.rename(columns={"index": "Date"})
    return df


def run(start_date: str = "2000-01-01", end_date: str | None = None, force: bool = False, dry_run: bool = False, limit: int = 0) -> None:
    cfg = load_config().get("rate_limit", {})
    limiter = RateLimiter(max_requests_per_minute=int(cfg.get("max_requests_per_minute", 30)))
    items = list(SECTOR_ETFS.items())
    if limit:
        items = items[:limit]
    for symbol, sector in items:
        path = DATA_ROOT / "sectors" / "etfs" / f"{symbol}.parquet"
        skip, reason, rows, first, last = should_skip_existing_file(path, start_date, force)
        if skip:
            status = "skipped"
            attempts = 0
            error = ""
            log_event(f"SKIP sector {symbol}: {reason}", "sectors.log")
        elif dry_run:
            log_event(f"DRY-RUN would download sector {symbol} -> {path}", "sectors.log")
            continue
        else:
            limiter.wait()
            df, attempts, error = retry_with_backoff(lambda: fetch(symbol, start_date, end_date))
            if df is None or df.empty:
                status = "failed"
                rows = 0
                first = last = ""
                log_event(f"FAILED sector {symbol}: {error or 'empty response'}", "sectors.log", "ERROR")
            else:
                df["symbol"] = symbol
                df["sector_name"] = sector
                df["source"] = "yfinance"
                df["downloaded_at"] = utc_now_iso()
                atomic_write_parquet(df, path)
                rows = len(df)
                first, last = date_range_from_df(df)
                status = "success"
                error = ""
                reason = ""
                log_event(f"OK sector {symbol}: {rows} rows {first}->{last}", "sectors.log")
        update_manifest({
            "dataset_group": "sector_etfs", "symbol": symbol, "source": "yfinance", "start_date": start_date,
            "end_date": end_date or "auto_today", "status": status, "rows": rows, "first_date": first,
            "last_date": last, "file_path": str(path), "attempts": attempts, "last_error": error,
            "downloaded_at": utc_now_iso(), "skipped_reason": reason if status == "skipped" else "",
        })


def main() -> None:
    parser = parse_common_args("Download Sector SPDR ETFs")
    args = parser.parse_args()
    run(args.start_date, args.end_date, args.force, args.dry_run, args.limit)


if __name__ == "__main__":
    main()
