#!/usr/bin/env python3
from __future__ import annotations

import os
from urllib.parse import urlencode

import pandas as pd
import requests

from download_utils import (
    DATA_ROOT,
    RateLimiter,
    atomic_write_parquet,
    date_range_from_df,
    load_config,
    load_env_file,
    log_event,
    parse_common_args,
    retry_with_backoff,
    should_skip_existing_file,
    update_manifest,
    utc_now_iso,
)

SERIES = [
    "FEDFUNDS", "DGS1", "DGS2", "DGS5", "DGS10", "DGS30", "T10Y2Y", "T10Y3M",
    "CPIAUCSL", "CPILFESL", "PCEPI", "PCEPILFE",
    "UNRATE", "PAYEMS", "INDPRO", "RSAFS", "UMCSENT",
    "BAA10Y", "BAMLC0A0CM", "NFCI",
]


def fetch_fred(series_id: str, start_date: str, api_key: str) -> pd.DataFrame:
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "observation_start": start_date,
    }
    url = "https://api.stlouisfed.org/fred/series/observations?" + urlencode(params)
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    data = response.json()
    obs = data.get("observations", [])
    df = pd.DataFrame(obs)
    if df.empty:
        return df
    df = df.rename(columns={"date": "Date"})
    df["value"] = pd.to_numeric(df["value"].replace(".", pd.NA), errors="coerce")
    return df[["Date", "value"]]


def run(start_date: str = "2000-01-01", end_date: str | None = None, force: bool = False, dry_run: bool = False, limit: int = 0) -> None:
    load_env_file()
    api_key_name = load_config().get("fred", {}).get("api_key_env", "FRED_API_KEY")
    api_key = os.getenv(api_key_name)
    items = SERIES[:limit] if limit else SERIES
    if not api_key:
        for sid in items:
            path = DATA_ROOT / "macro" / "fred" / f"{sid}.parquet"
            update_manifest({
                "dataset_group": "macro_fred", "symbol": sid, "source": "fred", "start_date": start_date,
                "end_date": end_date or "auto_today", "status": "failed", "rows": 0, "file_path": str(path),
                "attempts": 0, "last_error": f"{api_key_name} required", "downloaded_at": utc_now_iso(),
                "skipped_reason": "API key required",
            })
        log_event(f"FRED skipped: set {api_key_name} in .env or environment", "macro_fred.log", "WARNING")
        return
    cfg = load_config().get("rate_limit", {})
    limiter = RateLimiter(max_requests_per_minute=int(cfg.get("max_requests_per_minute", 30)))
    for sid in items:
        path = DATA_ROOT / "macro" / "fred" / f"{sid}.parquet"
        skip, reason, rows, first, last = should_skip_existing_file(path, start_date, force)
        if skip:
            status = "skipped"; attempts = 0; error = ""
            log_event(f"SKIP FRED {sid}: {reason}", "macro_fred.log")
        elif dry_run:
            log_event(f"DRY-RUN would download FRED {sid} -> {path}", "macro_fred.log")
            continue
        else:
            limiter.wait()
            df, attempts, error = retry_with_backoff(lambda sid=sid: fetch_fred(sid, start_date, api_key))
            if df is None or df.empty:
                status = "failed"; rows = 0; first = last = ""
                log_event(f"FAILED FRED {sid}: {error or 'empty response'}", "macro_fred.log", "ERROR")
            else:
                df["series_id"] = sid; df["source"] = "fred"; df["downloaded_at"] = utc_now_iso()
                atomic_write_parquet(df, path)
                rows = len(df); first, last = date_range_from_df(df)
                status = "success"; error = ""; reason = ""
                log_event(f"OK FRED {sid}: {rows} rows {first}->{last}", "macro_fred.log")
        update_manifest({
            "dataset_group": "macro_fred", "symbol": sid, "source": "fred", "start_date": start_date,
            "end_date": end_date or "auto_today", "status": status, "rows": rows, "first_date": first,
            "last_date": last, "file_path": str(path), "attempts": attempts, "last_error": error,
            "downloaded_at": utc_now_iso(), "skipped_reason": reason if status == "skipped" else "",
        })


def main() -> None:
    parser = parse_common_args("Download macro series from FRED")
    args = parser.parse_args()
    run(args.start_date, args.end_date, args.force, args.dry_run, args.limit)


if __name__ == "__main__":
    main()
