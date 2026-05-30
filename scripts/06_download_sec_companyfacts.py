#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import requests

from download_utils import (
    DATA_ROOT,
    ROOT,
    RateLimiter,
    atomic_write_json,
    load_config,
    load_env_file,
    log_event,
    parse_common_args,
    project_tickers,
    retry_with_backoff,
    should_skip_existing_file,
    update_manifest,
    utc_now_iso,
)


def cik_from_existing_info(ticker: str) -> str:
    path = ROOT / "AZIONI" / ticker / "info.parquet"
    if not path.exists():
        return ""
    try:
        df = pd.read_parquet(path)
        for col in ["uuid", "cik", "cikStr"]:
            if col in df.columns and pd.notna(df.loc[0, col]):
                digits = "".join(ch for ch in str(df.loc[0, col]) if ch.isdigit())
                if digits:
                    return digits.zfill(10)
    except Exception:
        return ""
    return ""


def ticker_keys(ticker: str) -> list[str]:
    base = ticker.upper()
    return list(dict.fromkeys([base, base.replace("-", "."), base.replace(".", "-")]))


def load_sec_ticker_map(headers: dict[str, str], dry_run: bool = False) -> dict[str, str]:
    cache = DATA_ROOT / "cache" / "sec_company_tickers.json"
    if cache.exists():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    elif dry_run:
        log_event("DRY-RUN would download SEC ticker-to-CIK map", "sec.log")
        return {}
    else:
        data = get_json("https://www.sec.gov/files/company_tickers.json", headers)
        atomic_write_json(data, cache)
    out = {}
    if isinstance(data, dict):
        for item in data.values():
            if isinstance(item, dict) and item.get("ticker") and item.get("cik_str"):
                out[str(item["ticker"]).upper()] = str(item["cik_str"]).zfill(10)
    return out


def headers_for_url(url: str, headers: dict[str, str]) -> dict[str, str]:
    clean = dict(headers)
    if "www.sec.gov" in url:
        clean.pop("Host", None)
    return clean


def get_json(url: str, headers: dict[str, str]) -> dict:
    response = requests.get(url, headers=headers_for_url(url, headers), timeout=45)
    response.raise_for_status()
    return response.json()


def save_sec_object(ticker: str, cik: str, kind: str, headers: dict[str, str], force: bool, dry_run: bool, limiter: RateLimiter) -> None:
    subdir = "submissions" if kind == "submissions" else "companyfacts"
    suffix = "submissions" if kind == "submissions" else "companyfacts"
    path = DATA_ROOT / "sec" / subdir / f"{ticker}_{suffix}.json"
    skip, reason, rows, _, _ = should_skip_existing_file(path, force=force)
    source = "sec_edgar"
    symbol = ticker
    if skip:
        status = "skipped"; attempts = 0; error = ""
        log_event(f"SKIP SEC {kind} {ticker}: {reason}", "sec.log")
    elif dry_run:
        log_event(f"DRY-RUN would download SEC {kind} {ticker} cik={cik}", "sec.log")
        return
    else:
        url = f"https://data.sec.gov/submissions/CIK{cik}.json" if kind == "submissions" else f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
        limiter.wait()
        data, attempts, error = retry_with_backoff(lambda: get_json(url, headers), max_retries=4, base_sleep=1.0, cooldown_after_errors=60)
        if not data:
            status = "failed"; rows = 0
            log_event(f"FAILED SEC {kind} {ticker}: {error or 'empty response'}", "sec.log", "ERROR")
        else:
            data["_paperbot_meta"] = {"ticker": ticker, "cik": cik, "source": source, "downloaded_at": utc_now_iso()}
            atomic_write_json(data, path)
            rows = 1; status = "success"; error = ""; reason = ""
            log_event(f"OK SEC {kind} {ticker}", "sec.log")
    update_manifest({
        "dataset_group": f"sec_{kind}", "symbol": symbol, "source": source, "start_date": "",
        "end_date": "auto_today", "status": status, "rows": rows, "file_path": str(path),
        "attempts": attempts, "last_error": error, "downloaded_at": utc_now_iso(),
        "skipped_reason": reason if status == "skipped" else "",
    })


def run(
    start_date: str = "2000-01-01",
    end_date: str | None = None,
    force: bool = False,
    dry_run: bool = False,
    limit: int = 0,
    ticker_filter: str | None = None,
) -> None:
    load_env_file()
    cfg = load_config().get("sec", {})
    ua = os.getenv(cfg.get("user_agent_env", "SEC_USER_AGENT"), cfg.get("default_user_agent", "PaperBot/1.0 contact@example.com"))
    if "contact@example.com" in ua:
        log_event("SEC_USER_AGENT is a placeholder. Set SEC_USER_AGENT='PaperBot/1.0 your@email' for production use.", "sec.log", "WARNING")
    headers = {"User-Agent": ua, "Accept-Encoding": "gzip, deflate", "Host": "data.sec.gov"}
    tickers = project_tickers()
    if ticker_filter:
        tickers = [t for t in tickers if t.upper() == ticker_filter.upper()]
    if limit:
        tickers = tickers[:limit]
    limiter = RateLimiter(max_requests_per_minute=300, min_interval_seconds=1.0 / float(cfg.get("requests_per_second", 5)))
    sec_map = load_sec_ticker_map(headers, dry_run=dry_run)
    for ticker in tickers:
        cik = cik_from_existing_info(ticker)
        if not cik:
            for key in ticker_keys(ticker):
                if key in sec_map:
                    cik = sec_map[key]
                    break
        if not cik:
            if dry_run:
                log_event(f"DRY-RUN would resolve CIK and download SEC data for {ticker}", "sec.log")
                continue
            for kind in ["submissions", "companyfacts"]:
                path = DATA_ROOT / "sec" / kind / f"{ticker}_{kind}.json"
                update_manifest({
                    "dataset_group": f"sec_{kind}", "symbol": ticker, "source": "sec_edgar", "status": "failed",
                    "rows": 0, "file_path": str(path), "attempts": 0, "last_error": "CIK missing",
                    "downloaded_at": utc_now_iso(), "skipped_reason": "CIK unavailable in info.parquet",
                })
            log_event(f"FAILED SEC {ticker}: CIK missing", "sec.log", "ERROR")
            continue
        save_sec_object(ticker, cik, "submissions", headers, force, dry_run, limiter)
        save_sec_object(ticker, cik, "companyfacts", headers, force, dry_run, limiter)


def main() -> None:
    parser = parse_common_args("Download raw SEC submissions and companyfacts JSON")
    parser.add_argument("--ticker", help="Optional single ticker to download, e.g. AAPL")
    args = parser.parse_args()
    run(args.start_date, args.end_date, args.force, args.dry_run, args.limit, args.ticker)


if __name__ == "__main__":
    main()
