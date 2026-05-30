#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import yfinance as yf

from test10_config import TEST_ROOT, parse_tickers
from ticker_download_utils import atomic_write_parquet, date_range, ensure_test10_dirs, record_result, retry, should_skip, utc_now_iso


def dataframe_from_obj(obj) -> pd.DataFrame:
    if obj is None:
        return pd.DataFrame()
    if isinstance(obj, pd.Series):
        return obj.reset_index()
    if isinstance(obj, pd.DataFrame):
        return obj.reset_index() if obj.index.name or not isinstance(obj.index, pd.RangeIndex) else obj.copy()
    if isinstance(obj, dict):
        return pd.DataFrame([obj])
    if isinstance(obj, list):
        return pd.DataFrame(obj)
    return pd.DataFrame()


def add_meta(df: pd.DataFrame, ticker: str) -> pd.DataFrame:
    out = df.copy()
    if "index" in out.columns and "Date" not in out.columns:
        out = out.rename(columns={"index": "Date"})
    out["ticker"] = ticker
    out["source"] = "yfinance"
    out["downloaded_at"] = utc_now_iso()
    return out


def write_dataset(group: str, ticker: str, name: str, df: pd.DataFrame, force: bool, start_date: str) -> None:
    path = TEST_ROOT / "raw" / "equities" / ticker / f"{name}.parquet"
    skip, reason, rows, first, last = should_skip(path, force)
    if skip:
        record_result(group, ticker, "yfinance", path, "skipped", rows, first, last, skipped_reason=reason, start_date=start_date)
        return
    if df.empty:
        record_result(group, ticker, "yfinance", path, "failed", 0, attempts=1, error="empty dataset", start_date=start_date)
        return
    out = add_meta(df, ticker)
    atomic_write_parquet(out, path)
    first, last = date_range(out, "Date" if "Date" in out.columns else out.columns[0])
    record_result(group, ticker, "yfinance", path, "success", len(out), first, last, attempts=1, start_date=start_date)


def download_ticker(ticker: str, start_date: str, force: bool, dry_run: bool) -> None:
    base = TEST_ROOT / "raw" / "equities" / ticker
    base.mkdir(parents=True, exist_ok=True)
    if dry_run:
        print(f"DRY_RUN equity {ticker}")
        return
    tk = yf.Ticker(ticker)
    history, attempts, error = retry(lambda: tk.history(start=start_date, auto_adjust=False, actions=True).reset_index())
    if history is None or history.empty:
        record_result("equity_history", ticker, "yfinance", base / "history.parquet", "failed", attempts=attempts, error=error, start_date=start_date)
    else:
        write_dataset("equity_history", ticker, "history", history, force, start_date)

    datasets = {
        "dividends": lambda: dataframe_from_obj(tk.dividends),
        "splits": lambda: dataframe_from_obj(tk.splits),
        "actions": lambda: dataframe_from_obj(tk.actions),
        "info": lambda: dataframe_from_obj(tk.info),
        "income_stmt": lambda: dataframe_from_obj(tk.income_stmt),
        "balance_sheet": lambda: dataframe_from_obj(tk.balance_sheet),
        "cashflow": lambda: dataframe_from_obj(tk.cashflow),
        "quarterly_income_stmt": lambda: dataframe_from_obj(tk.quarterly_income_stmt),
        "quarterly_balance_sheet": lambda: dataframe_from_obj(tk.quarterly_balance_sheet),
        "quarterly_cashflow": lambda: dataframe_from_obj(tk.quarterly_cashflow),
        "recommendations": lambda: dataframe_from_obj(tk.recommendations),
        "news": lambda: dataframe_from_obj(tk.news),
    }
    for name, getter in datasets.items():
        df, attempts, error = retry(getter)
        path = base / f"{name}.parquet"
        if df is None or df.empty:
            record_result(f"equity_{name}", ticker, "yfinance", path, "failed", attempts=attempts, error=error or "empty or unavailable", start_date=start_date)
        else:
            write_dataset(f"equity_{name}", ticker, name, df, force, start_date)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ticker")
    parser.add_argument("--tickers")
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    ensure_test10_dirs()
    tickers = [args.ticker.upper()] if args.ticker else parse_tickers(args.tickers)
    for ticker in tickers:
        download_ticker(ticker, args.start_date, args.force, args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
