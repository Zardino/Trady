#!/usr/bin/env python3
from __future__ import annotations

import argparse

import pandas as pd
import yfinance as yf

from test10_config import TEST_ROOT, parse_tickers
from ticker_download_utils import atomic_write_parquet, date_range, ensure_test10_dirs, record_result, retry, should_skip, utc_now_iso


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tickers")
    parser.add_argument("--ticker")
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        import lxml  # noqa: F401
    except Exception as exc:
        raise SystemExit(f"lxml mancante: installa requirements.txt. Dettaglio: {exc}")
    ensure_test10_dirs()
    tickers = [args.ticker.upper()] if args.ticker else parse_tickers(args.tickers)
    for ticker in tickers:
        path = TEST_ROOT / "raw" / "earnings" / f"{ticker}_earnings_dates.parquet"
        if args.dry_run:
            print(f"DRY_RUN earnings {ticker} -> {path}")
            continue
        skip, reason, rows, first, last = should_skip(path, args.force)
        if skip:
            record_result("earnings", ticker, "yfinance", path, "skipped", rows, first, last, skipped_reason=reason, start_date=args.start_date)
            continue
        df, attempts, error = retry(lambda t=ticker: yf.Ticker(t).get_earnings_dates(limit=100))
        if df is None or df.empty:
            record_result("earnings", ticker, "yfinance", path, "failed", attempts=attempts, error=error or "empty", start_date=args.start_date)
            continue
        out = df.reset_index().rename(columns={"Earnings Date": "earnings_date", "EPS Estimate": "eps_estimate", "Reported EPS": "reported_eps", "Surprise(%)": "surprise"})
        if "earnings_date" not in out.columns:
            out = out.rename(columns={out.columns[0]: "earnings_date"})
        out["ticker"] = ticker
        out["source"] = "yfinance"
        out["downloaded_at"] = utc_now_iso()
        atomic_write_parquet(out, path)
        first, last = date_range(out, "earnings_date")
        record_result("earnings", ticker, "yfinance", path, "success", len(out), first, last, attempts=attempts, start_date=args.start_date)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
