#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os

import requests

from test10_config import TEST_ROOT, parse_tickers
from ticker_download_utils import RateLimiter, atomic_write_json, ensure_test10_dirs, load_env, record_result, retry, should_skip


def get_json(url: str, headers: dict[str, str]) -> dict:
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    return resp.json()


def cik_map(headers: dict[str, str]) -> dict[str, str]:
    data = get_json("https://www.sec.gov/files/company_tickers.json", headers)
    return {v["ticker"].upper(): str(v["cik_str"]).zfill(10) for v in data.values()}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tickers")
    parser.add_argument("--ticker")
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    load_env()
    user_agent = os.environ.get("SEC_USER_AGENT")
    if not user_agent:
        raise SystemExit("SEC_USER_AGENT mancante: inserisci in .env un User-Agent con progetto ed email reale oppure usa --skip-sec.")
    ensure_test10_dirs()
    headers = {"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate", "Accept": "application/json"}
    tickers = [args.ticker.upper()] if args.ticker else parse_tickers(args.tickers)
    if args.dry_run:
        for ticker in tickers:
            print(f"DRY_RUN sec {ticker}")
        return 0
    mapping, _, err = retry(lambda: cik_map(headers), base_sleep=2.0, cooldown=60)
    if not mapping:
        raise SystemExit(f"Impossibile scaricare SEC ticker map: {err}")
    limiter = RateLimiter(0.25)
    for ticker in tickers:
        cik = mapping.get(ticker)
        if not cik:
            for kind in ["submissions", "companyfacts"]:
                path = TEST_ROOT / "raw" / "sec" / kind / f"{ticker}_{kind[:-1] if kind.endswith('s') else kind}.json"
                record_result(f"sec_{kind}", ticker, "SEC", path, "failed", error="CIK not found", start_date=args.start_date)
            continue
        jobs = [
            ("submissions", TEST_ROOT / "raw" / "sec" / "submissions" / f"{ticker}_submissions.json", f"https://data.sec.gov/submissions/CIK{cik}.json"),
            ("companyfacts", TEST_ROOT / "raw" / "sec" / "companyfacts" / f"{ticker}_companyfacts.json", f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"),
        ]
        for kind, path, url in jobs:
            skip, reason, rows, first, last = should_skip(path, args.force)
            if skip:
                record_result(f"sec_{kind}", ticker, "SEC", path, "skipped", rows, first, last, skipped_reason=reason, start_date=args.start_date)
                continue
            limiter.wait()
            data, attempts, error = retry(lambda u=url: get_json(u, headers), base_sleep=2.0, cooldown=60)
            if not data:
                record_result(f"sec_{kind}", ticker, "SEC", path, "failed", attempts=attempts, error=error or "empty", start_date=args.start_date)
                continue
            atomic_write_json(data, path)
            record_result(f"sec_{kind}", ticker, "SEC", path, "success", 1, attempts=attempts, start_date=args.start_date)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
