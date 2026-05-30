#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os

import pandas as pd
import requests

from test10_config import TEST_ROOT, load_test10_config
from ticker_download_utils import RateLimiter, atomic_write_parquet, date_range, ensure_test10_dirs, load_env, record_result, retry, should_skip, utc_now_iso


def fetch_series(series_id: str, api_key: str, start_date: str) -> pd.DataFrame:
    url = "https://api.stlouisfed.org/fred/series/observations"
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "observation_start": start_date,
    }
    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    rows = resp.json().get("observations", [])
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.rename(columns={"date": "Date"})
    df["value"] = pd.to_numeric(df["value"].replace(".", pd.NA), errors="coerce")
    return df[["Date", "value"]]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    load_env()
    api_key = os.environ.get("FRED_API_KEY")
    if not api_key:
        raise SystemExit("FRED_API_KEY mancante: inseriscila in .env oppure usa --skip-fred nel runner.")
    ensure_test10_dirs()
    limiter = RateLimiter(1.0)
    for series_id in load_test10_config().get("fred_series", []):
        path = TEST_ROOT / "raw" / "macro" / "fred" / f"{series_id}.parquet"
        if args.dry_run:
            print(f"DRY_RUN fred {series_id} -> {path}")
            continue
        skip, reason, rows, first, last = should_skip(path, args.force)
        if skip:
            record_result("macro_fred", series_id, "FRED", path, "skipped", rows, first, last, skipped_reason=reason, start_date=args.start_date)
            continue
        limiter.wait()
        df, attempts, error = retry(lambda sid=series_id: fetch_series(sid, api_key, args.start_date))
        if df is None or df.empty:
            record_result("macro_fred", series_id, "FRED", path, "failed", attempts=attempts, error=error or "empty", start_date=args.start_date)
            continue
        df["series_id"] = series_id
        df["source"] = "FRED"
        df["downloaded_at"] = utc_now_iso()
        atomic_write_parquet(df, path)
        first, last = date_range(df)
        record_result("macro_fred", series_id, "FRED", path, "success", len(df), first, last, attempts=attempts, start_date=args.start_date)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
