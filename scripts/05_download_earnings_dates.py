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
    project_tickers,
    retry_with_backoff,
    should_skip_existing_file,
    update_manifest,
    utc_now_iso,
)


def fetch_yf_earnings(ticker: str) -> pd.DataFrame:
    df = yf.Ticker(ticker).get_earnings_dates(limit=100)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.reset_index()
    first_col = df.columns[0]
    df = df.rename(columns={
        first_col: "earnings_date",
        "EPS Estimate": "eps_estimate",
        "Reported EPS": "reported_eps",
        "Surprise(%)": "surprise",
    })
    for col in ["eps_estimate", "reported_eps", "surprise"]:
        if col not in df.columns:
            df[col] = pd.NA
    return df[["earnings_date", "eps_estimate", "reported_eps", "surprise"]]


def run(start_date: str = "2000-01-01", end_date: str | None = None, force: bool = False, dry_run: bool = False, limit: int = 0) -> None:
    tickers = project_tickers()
    if limit:
        tickers = tickers[:limit]
    limiter = RateLimiter(max_requests_per_minute=12)
    for ticker in tickers:
        path = DATA_ROOT / "earnings" / f"{ticker}_earnings_dates.parquet"
        skip, reason, rows, first, last = should_skip_existing_file(path, start_date, force)
        if skip:
            status = "skipped"; attempts = 0; error = ""
            log_event(f"SKIP earnings {ticker}: {reason}", "earnings.log")
        elif dry_run:
            log_event(f"DRY-RUN would download earnings {ticker}", "earnings.log")
            continue
        else:
            limiter.wait()
            df, attempts, error = retry_with_backoff(lambda ticker=ticker: fetch_yf_earnings(ticker), max_retries=3, base_sleep=3.0, cooldown_after_errors=90)
            if df is None or df.empty:
                status = "failed"; rows = 0; first = last = ""
                log_event(f"FAILED earnings {ticker}: {error or 'empty response'}", "earnings.log", "ERROR")
            else:
                df["ticker"] = ticker; df["source"] = "yfinance"; df["downloaded_at"] = utc_now_iso()
                atomic_write_parquet(df, path)
                rows = len(df); first, last = date_range_from_df(df, "earnings_date")
                status = "success"; error = ""; reason = ""
                log_event(f"OK earnings {ticker}: {rows} rows {first}->{last}", "earnings.log")
        update_manifest({
            "dataset_group": "earnings_dates", "symbol": ticker, "source": "yfinance", "start_date": start_date,
            "end_date": end_date or "auto_today", "status": status, "rows": rows, "first_date": first,
            "last_date": last, "file_path": str(path), "attempts": attempts, "last_error": error,
            "downloaded_at": utc_now_iso(), "skipped_reason": reason if status == "skipped" else "",
        })


def main() -> None:
    parser = parse_common_args("Best-effort earnings dates via free sources")
    args = parser.parse_args()
    run(args.start_date, args.end_date, args.force, args.dry_run, args.limit)


if __name__ == "__main__":
    main()
