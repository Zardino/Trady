#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

from download_utils import (
    DATA_ROOT,
    RateLimiter,
    atomic_write_parquet,
    date_range_from_df,
    load_config,
    log_event,
    normalize_symbol_for_filename,
    parse_common_args,
    retry_with_backoff,
    should_skip_existing_file,
    update_manifest,
    utc_now_iso,
)

GROUPS = {
    "benchmarks": ["SPY", "QQQ", "IWM", "DIA"],
    "indices": ["^GSPC", "^IXIC", "^DJI", "^RUT"],
    "volatility": ["^VIX", "^VXN", "^VVIX"],
    "bonds": ["TLT", "IEF", "SHY", "HYG", "LQD"],
    "commodities": ["GLD", "SLV", "USO", "DBC"],
}


def output_path(group: str, symbol: str) -> Path:
    return DATA_ROOT / "market" / group / f"{normalize_symbol_for_filename(symbol)}.parquet"


def stooq_symbol(symbol: str) -> str:
    mapping = {"^GSPC": "^spx", "^IXIC": "^ndq", "^DJI": "^dji", "^RUT": "^rut"}
    return mapping.get(symbol, f"{symbol.lower()}.us")


def fetch_stooq(symbol: str, start_date: str) -> pd.DataFrame:
    url = f"https://stooq.com/q/d/l/?s={stooq_symbol(symbol)}&d1={start_date.replace('-', '')}&i=d"
    df = pd.read_csv(url)
    if df.empty or "Date" not in df.columns:
        return pd.DataFrame()
    if "Adj Close" not in df.columns and "Close" in df.columns:
        df["Adj Close"] = df["Close"]
    return df


def fetch_yfinance(symbol: str, start_date: str, end_date: str | None) -> pd.DataFrame:
    df = yf.download(symbol, start=start_date, end=end_date, progress=False, auto_adjust=False, actions=True, threads=False)
    if df.empty:
        return df
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [c[0] for c in df.columns]
    df = df.reset_index()
    if "Date" not in df.columns and "index" in df.columns:
        df = df.rename(columns={"index": "Date"})
    return df


def download_symbol(group: str, symbol: str, start_date: str, end_date: str | None, force: bool, dry_run: bool, limiter: RateLimiter) -> None:
    path = output_path(group, symbol)
    skip, reason, rows, first, last = should_skip_existing_file(path, start_date, force)
    if skip:
        update_manifest({
            "dataset_group": f"market_{group}", "symbol": symbol, "source": "yfinance/stooq", "start_date": start_date,
            "end_date": end_date or "auto_today", "status": "skipped", "rows": rows, "first_date": first,
            "last_date": last, "file_path": str(path), "attempts": 0, "downloaded_at": utc_now_iso(),
            "skipped_reason": reason,
        })
        log_event(f"SKIP market/{group} {symbol}: {reason}", "market.log")
        return
    if dry_run:
        log_event(f"DRY-RUN would download market/{group} {symbol} -> {path}", "market.log")
        return
    limiter.wait()
    result, attempts, error = retry_with_backoff(lambda: fetch_yfinance(symbol, start_date, end_date), **retry_kwargs())
    source = "yfinance"
    if result is None or result.empty:
        result, attempts2, error2 = retry_with_backoff(lambda: fetch_stooq(symbol, start_date), **retry_kwargs())
        attempts += attempts2
        error = error2 or error
        source = "stooq"
    if result is None or result.empty:
        status = "failed"
        rows = 0
        first = last = ""
        log_event(f"FAILED market/{group} {symbol}: {error or 'empty response'}", "market.log", "ERROR")
    else:
        result["symbol"] = symbol
        result["source"] = source
        result["downloaded_at"] = utc_now_iso()
        atomic_write_parquet(result, path)
        rows = len(result)
        first, last = date_range_from_df(result)
        status = "success"
        error = ""
        log_event(f"OK market/{group} {symbol}: {rows} rows {first}->{last}", "market.log")
    update_manifest({
        "dataset_group": f"market_{group}", "symbol": symbol, "source": source, "start_date": start_date,
        "end_date": end_date or "auto_today", "status": status, "rows": rows, "first_date": first,
        "last_date": last, "file_path": str(path), "attempts": attempts, "last_error": error,
        "downloaded_at": utc_now_iso(), "skipped_reason": "",
    })


def retry_kwargs() -> dict:
    cfg = load_config().get("rate_limit", {})
    return {
        "max_retries": int(cfg.get("max_retries", 5)),
        "backoff_multiplier": float(cfg.get("backoff_multiplier", 2.0)),
        "base_sleep": float(cfg.get("min_sleep_seconds", 1.0)),
        "cooldown_after_errors": float(cfg.get("cooldown_after_errors", 60)),
        "retry_exceptions": (Exception,),
    }


def run(start_date: str = "2000-01-01", end_date: str | None = None, force: bool = False, dry_run: bool = False, limit: int = 0) -> None:
    cfg = load_config().get("rate_limit", {})
    limiter = RateLimiter(max_requests_per_minute=int(cfg.get("max_requests_per_minute", 30)))
    items = [(g, s) for g, symbols in GROUPS.items() for s in symbols]
    if limit:
        items = items[:limit]
    for group, symbol in items:
        download_symbol(group, symbol, start_date, end_date, force, dry_run, limiter)


def main() -> None:
    parser = parse_common_args("Download free market benchmarks, indices, volatility, bonds, and commodities")
    args = parser.parse_args()
    run(args.start_date, args.end_date, args.force, args.dry_run, args.limit)


if __name__ == "__main__":
    main()
