#!/usr/bin/env python3
from __future__ import annotations

import argparse
from io import StringIO
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import warnings
from datetime import date, datetime, timezone
from functools import reduce
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd
import requests
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "full_data_config.json"
FULL_ROOT = ROOT / "FULL_DATASET"

MANIFEST_COLUMNS = [
    "dataset_group", "symbol", "source", "start_date", "end_date", "status",
    "rows", "first_date", "last_date", "file_path", "attempts", "last_error",
    "downloaded_at", "skipped_reason", "batch_name",
]

SECTOR_ETF_BY_SECTOR = {
    "Information Technology": "XLK",
    "Technology": "XLK",
    "Financials": "XLF",
    "Financial Services": "XLF",
    "Health Care": "XLV",
    "Healthcare": "XLV",
    "Consumer Discretionary": "XLY",
    "Consumer Cyclical": "XLY",
    "Industrials": "XLI",
    "Energy": "XLE",
    "Consumer Staples": "XLP",
    "Consumer Defensive": "XLP",
    "Utilities": "XLU",
    "Materials": "XLB",
    "Basic Materials": "XLB",
    "Real Estate": "XLRE",
    "Communication Services": "XLC",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_config() -> dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {"start_date": "2000-01-01", "output_root": "FULL_DATASET", "max_nan_ratio_feature": 0.35}


def load_env() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def full_dirs() -> list[Path]:
    dirs = [
        FULL_ROOT / "universe",
        FULL_ROOT / "raw" / "equities",
        FULL_ROOT / "raw" / "market" / "benchmarks",
        FULL_ROOT / "raw" / "market" / "indices",
        FULL_ROOT / "raw" / "market" / "volatility",
        FULL_ROOT / "raw" / "market" / "bonds",
        FULL_ROOT / "raw" / "market" / "commodities",
        FULL_ROOT / "raw" / "sectors" / "etfs",
        FULL_ROOT / "raw" / "macro" / "fred",
        FULL_ROOT / "raw" / "macro" / "treasury",
        FULL_ROOT / "raw" / "earnings",
        FULL_ROOT / "raw" / "sec" / "submissions",
        FULL_ROOT / "raw" / "sec" / "companyfacts",
        FULL_ROOT / "raw" / "breadth",
        FULL_ROOT / "processed",
        FULL_ROOT / "targets",
        FULL_ROOT / "features",
        FULL_ROOT / "ml_ready",
        FULL_ROOT / "manifests",
        FULL_ROOT / "logs",
        FULL_ROOT / "reports",
    ]
    return dirs


def ensure_dirs() -> None:
    for d in full_dirs():
        d.mkdir(parents=True, exist_ok=True)


def normalize_symbol(symbol: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", symbol.replace("^", "IDX_"))


def to_yfinance_ticker(ticker: str) -> str:
    return ticker.replace(".", "-").strip().upper()


def sanitize_error(message: Any) -> str:
    return re.sub(r"(api_key=)[^&\s)]+", r"\1***", str(message))


def log_event(message: str, level: str = "INFO", name: str = "full_pipeline.log") -> None:
    ensure_dirs()
    line = f"{utc_now_iso()} [{level}] {message}"
    with (FULL_ROOT / "logs" / name).open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def atomic_write_parquet(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    out.columns = [str(c) for c in out.columns]
    with tempfile.NamedTemporaryFile(delete=False, suffix=".parquet", dir=str(path.parent)) as tmp:
        tmp_path = Path(tmp.name)
    try:
        out.to_parquet(tmp_path, index=False)
        tmp_path.replace(path)
    finally:
        tmp_path.unlink(missing_ok=True)


def atomic_write_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json", dir=str(path.parent), mode="w", encoding="utf-8") as tmp:
        json.dump(data, tmp, indent=2, sort_keys=True)
        tmp_path = Path(tmp.name)
    try:
        tmp_path.replace(path)
    finally:
        tmp_path.unlink(missing_ok=True)


def date_range(df: pd.DataFrame, column: str = "Date") -> tuple[str, str]:
    if df.empty or column not in df.columns:
        return "", ""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        dt = pd.to_datetime(df[column], errors="coerce", utc=True)
    if not dt.notna().any():
        return "", ""
    return dt.min().date().isoformat(), dt.max().date().isoformat()


def normalize_manifest(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in MANIFEST_COLUMNS:
        if col not in out.columns:
            out[col] = ""
    out = out[MANIFEST_COLUMNS]
    text_cols = [c for c in MANIFEST_COLUMNS if c not in {"rows", "attempts"}]
    for col in text_cols:
        out[col] = out[col].fillna("").astype(str)
    out["rows"] = pd.to_numeric(out["rows"].replace("", 0), errors="coerce").fillna(0).astype("int64")
    out["attempts"] = pd.to_numeric(out["attempts"].replace("", 0), errors="coerce").fillna(0).astype("int64")
    return out


def manifest_csv_path() -> Path:
    return FULL_ROOT / "manifests" / "download_manifest.csv"


def load_manifest() -> pd.DataFrame:
    ensure_dirs()
    path = manifest_csv_path()
    if path.exists():
        return normalize_manifest(pd.read_csv(path))
    return pd.DataFrame(columns=MANIFEST_COLUMNS)


def save_manifest(df: pd.DataFrame) -> None:
    ensure_dirs()
    out = normalize_manifest(df)
    out.to_csv(manifest_csv_path(), index=False)
    out.to_parquet(FULL_ROOT / "manifests" / "download_manifest.parquet", index=False)


def update_manifest(record: dict[str, Any]) -> None:
    df = load_manifest()
    clean = normalize_manifest(pd.DataFrame([{c: record.get(c, "") for c in MANIFEST_COLUMNS}])).iloc[0].to_dict()
    mask = (
        (df["dataset_group"].astype(str) == str(clean["dataset_group"]))
        & (df["symbol"].astype(str) == str(clean["symbol"]))
        & (df["file_path"].astype(str) == str(clean["file_path"]))
        & (df["batch_name"].astype(str) == str(clean["batch_name"]))
    )
    if mask.any():
        for col in MANIFEST_COLUMNS:
            df.loc[mask, col] = clean[col]
    else:
        df = pd.concat([df, pd.DataFrame([clean])], ignore_index=True)
    save_manifest(df)


def record_result(group: str, symbol: str, source: str, path: Path, status: str, rows: int = 0, first: str = "", last: str = "", attempts: int = 0, error: str = "", skipped_reason: str = "", start_date: str = "2000-01-01", batch_name: str = "") -> None:
    update_manifest({
        "dataset_group": group, "symbol": symbol, "source": source, "start_date": start_date,
        "end_date": "auto_today", "status": status, "rows": rows, "first_date": first,
        "last_date": last, "file_path": str(path), "attempts": attempts,
        "last_error": sanitize_error(error), "downloaded_at": utc_now_iso(),
        "skipped_reason": skipped_reason, "batch_name": batch_name,
    })


def retry(fn: Callable[[], Any], max_retries: int = 5, base_sleep: float = 1.0, backoff: float = 2.0, cooldown: float = 60.0) -> tuple[Any, int, str]:
    last = ""
    for attempt in range(1, max_retries + 1):
        try:
            return fn(), attempt, ""
        except Exception as exc:
            last = sanitize_error(f"{type(exc).__name__}: {exc}")
            text = last.lower()
            if "429" in text or "rate" in text:
                time.sleep(cooldown)
            elif attempt < max_retries:
                time.sleep(base_sleep * (backoff ** (attempt - 1)) + random.uniform(0, 1))
    return None, max_retries, last


class RateLimiter:
    def __init__(self, seconds: float = 1.0) -> None:
        self.seconds = seconds
        self.last = 0.0

    def wait(self) -> None:
        delay = max(0.0, self.seconds - (time.monotonic() - self.last))
        if delay:
            log_event(f"rate-limit sleep {delay:.2f}s")
            time.sleep(delay)
        self.last = time.monotonic()


def should_skip(path: Path, force: bool = False) -> tuple[bool, str, int, str, str]:
    if force:
        return False, "force", 0, "", ""
    if not path.exists() or path.stat().st_size == 0:
        return False, "missing", 0, "", ""
    try:
        if path.suffix == ".parquet":
            df = pd.read_parquet(path)
            first, last = date_range(df, "Date" if "Date" in df.columns else df.columns[0])
            return True, "existing", len(df), first, last
        if path.suffix == ".json":
            return True, "existing_json", 1, "", ""
    except Exception as exc:
        return False, f"read_error:{sanitize_error(exc)}", 0, "", ""
    return True, "existing", 0, "", ""


def dataframe_from_obj(obj: Any) -> pd.DataFrame:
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


def add_meta(df: pd.DataFrame, symbol_col: str, symbol: str, source: str) -> pd.DataFrame:
    out = df.copy()
    if "Date" not in out.columns and "index" in out.columns:
        out = out.rename(columns={"index": "Date"})
    out[symbol_col] = symbol
    out["source"] = source
    out["downloaded_at"] = utc_now_iso()
    return out


def universe_path() -> Path:
    return FULL_ROOT / "universe" / "sp500_current_constituents.csv"


def fetch_universe(dry_run: bool = False) -> pd.DataFrame:
    ensure_dirs()
    if dry_run:
        log_event("DRY_RUN universe fetch from Wikipedia")
        return pd.DataFrame()
    url = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    headers = {"User-Agent": "PaperBotFullDataset/1.0 https://github.com/local/PaperBot"}
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    tables = pd.read_html(StringIO(resp.text))
    raw = tables[0]
    df = pd.DataFrame({
        "ticker_original": raw["Symbol"].astype(str),
        "ticker_yfinance": raw["Symbol"].astype(str).map(to_yfinance_ticker),
        "company_name": raw["Security"].astype(str),
        "sector": raw["GICS Sector"].astype(str),
        "industry": raw["GICS Sub-Industry"].astype(str),
        "date_added": raw.get("Date added", pd.Series([""] * len(raw))).fillna("").astype(str),
        "source": "Wikipedia S&P 500 current constituents",
        "fetched_at": utc_now_iso(),
    })
    df.to_csv(universe_path(), index=False)
    log_event(f"universe saved rows={len(df)} path={universe_path()}")
    return df


def load_universe(max_tickers: int | None = None) -> pd.DataFrame:
    if not universe_path().exists():
        return fetch_universe(False)
    df = pd.read_csv(universe_path())
    if max_tickers:
        return df.head(max_tickers).copy()
    return df.copy()


def batch_name(max_tickers: int | None, batch_size: int | None) -> str:
    if max_tickers == 25:
        return "smoke_25"
    if max_tickers == 100:
        return "medium_100"
    if max_tickers:
        return f"first_{max_tickers}"
    return f"full_b{batch_size or 'all'}"


def write_dataset(group: str, symbol: str, source: str, path: Path, df: pd.DataFrame, force: bool, start_date: str, batch: str) -> None:
    skip, reason, rows, first, last = should_skip(path, force)
    if skip:
        record_result(group, symbol, source, path, "skipped", rows, first, last, skipped_reason=reason, start_date=start_date, batch_name=batch)
        return
    if df.empty:
        record_result(group, symbol, source, path, "failed", 0, attempts=1, error="empty or unavailable", start_date=start_date, batch_name=batch)
        return
    atomic_write_parquet(df, path)
    first, last = date_range(df, "Date" if "Date" in df.columns else df.columns[0])
    record_result(group, symbol, source, path, "success", len(df), first, last, attempts=1, start_date=start_date, batch_name=batch)


def download_equity_data(start_date: str, max_tickers: int | None = None, force: bool = False, dry_run: bool = False, batch_size: int | None = None) -> None:
    if dry_run and not universe_path().exists():
        log_event(f"DRY_RUN equity would use Wikipedia universe max_tickers={max_tickers or 'all'}")
        return
    uni = load_universe(max_tickers)
    batch = batch_name(max_tickers, batch_size)
    limiter = RateLimiter(1.0)
    for i, row in uni.reset_index(drop=True).iterrows():
        ticker = str(row["ticker_yfinance"])
        log_event(f"equity {i + 1}/{len(uni)} {ticker} batch={batch}")
        base = FULL_ROOT / "raw" / "equities" / ticker
        base.mkdir(parents=True, exist_ok=True)
        if dry_run:
            continue
        limiter.wait()
        tk = yf.Ticker(ticker)
        history_path = base / "history.parquet"
        skip, reason, rows, first, last = should_skip(history_path, force)
        if skip:
            record_result("equity_history", ticker, "yfinance", history_path, "skipped", rows, first, last, skipped_reason=reason, start_date=start_date, batch_name=batch)
        else:
            history, attempts, error = retry(lambda: tk.history(start=start_date, auto_adjust=False, actions=True).reset_index())
            if history is None or history.empty:
                record_result("equity_history", ticker, "yfinance", history_path, "failed", attempts=attempts, error=error or "empty", start_date=start_date, batch_name=batch)
            else:
                write_dataset("equity_history", ticker, "yfinance", history_path, add_meta(history, "ticker", ticker, "yfinance"), force, start_date, batch)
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
            path = base / f"{name}.parquet"
            skip, reason, rows, first, last = should_skip(path, force)
            if skip:
                record_result(f"equity_{name}", ticker, "yfinance", path, "skipped", rows, first, last, skipped_reason=reason, start_date=start_date, batch_name=batch)
                continue
            df, attempts, error = retry(getter)
            if df is None or df.empty:
                record_result(f"equity_{name}", ticker, "yfinance", path, "failed", attempts=attempts, error=error or "empty or unavailable", start_date=start_date, batch_name=batch)
            else:
                write_dataset(f"equity_{name}", ticker, "yfinance", path, add_meta(df, "ticker", ticker, "yfinance"), force, start_date, batch)


def yf_download_symbol(symbol: str, path: Path, group: str, start_date: str, force: bool, dry_run: bool, batch: str) -> None:
    if dry_run:
        log_event(f"DRY_RUN {group} {symbol} -> {path}")
        return
    skip, reason, rows, first, last = should_skip(path, force)
    if skip:
        record_result(group, symbol, "yfinance", path, "skipped", rows, first, last, skipped_reason=reason, start_date=start_date, batch_name=batch)
        return
    df, attempts, error = retry(lambda: yf.download(symbol, start=start_date, auto_adjust=False, progress=False).reset_index())
    if df is None or df.empty:
        record_result(group, symbol, "yfinance", path, "failed", attempts=attempts, error=error or "empty", start_date=start_date, batch_name=batch)
        return
    if getattr(df.columns, "nlevels", 1) > 1:
        df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
    df = add_meta(df, "symbol", symbol, "yfinance")
    atomic_write_parquet(df, path)
    first, last = date_range(df)
    record_result(group, symbol, "yfinance", path, "success", len(df), first, last, attempts=attempts, start_date=start_date, batch_name=batch)


def download_market_context(start_date: str, force: bool = False, dry_run: bool = False, batch: str = "global") -> None:
    cfg = load_config()
    groups = {
        "benchmarks": ("benchmark_symbols", "market_benchmarks"),
        "indices": ("index_symbols", "market_indices"),
        "volatility": ("volatility_symbols", "market_volatility"),
        "bonds": ("bond_symbols", "market_bonds"),
        "commodities": ("commodity_symbols", "market_commodities"),
    }
    for folder, (key, group) in groups.items():
        for symbol in cfg.get(key, []):
            path = FULL_ROOT / "raw" / "market" / folder / f"{normalize_symbol(symbol)}.parquet"
            yf_download_symbol(symbol, path, group, start_date, force, dry_run, batch)


def download_sector_etfs(start_date: str, force: bool = False, dry_run: bool = False, batch: str = "global") -> None:
    for symbol in load_config().get("sector_etfs", []):
        path = FULL_ROOT / "raw" / "sectors" / "etfs" / f"{symbol}.parquet"
        yf_download_symbol(symbol, path, "sector_etfs", start_date, force, dry_run, batch)


def fetch_fred_series(series_id: str, api_key: str, start_date: str) -> pd.DataFrame:
    url = "https://api.stlouisfed.org/fred/series/observations"
    params = {"series_id": series_id, "api_key": api_key, "file_type": "json", "observation_start": start_date}
    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    df = pd.DataFrame(resp.json().get("observations", []))
    if df.empty:
        return df
    df = df.rename(columns={"date": "Date"})
    df["value"] = pd.to_numeric(df["value"].replace(".", pd.NA), errors="coerce")
    return df[["Date", "value"]]


def download_macro_fred(start_date: str, force: bool = False, dry_run: bool = False, batch: str = "global") -> None:
    load_env()
    api_key = os.environ.get("FRED_API_KEY")
    if not api_key:
        raise SystemExit("FRED_API_KEY mancante: inseriscila in .env come FRED_API_KEY=... oppure rilancia con --skip-fred.")
    limiter = RateLimiter(1.0)
    for series_id in load_config().get("fred_series", []):
        path = FULL_ROOT / "raw" / "macro" / "fred" / f"{series_id}.parquet"
        if dry_run:
            log_event(f"DRY_RUN fred {series_id}")
            continue
        skip, reason, rows, first, last = should_skip(path, force)
        if skip:
            record_result("macro_fred", series_id, "FRED", path, "skipped", rows, first, last, skipped_reason=reason, start_date=start_date, batch_name=batch)
            continue
        limiter.wait()
        df, attempts, error = retry(lambda sid=series_id: fetch_fred_series(sid, api_key, start_date))
        if df is None or df.empty:
            record_result("macro_fred", series_id, "FRED", path, "failed", attempts=attempts, error=error or "empty", start_date=start_date, batch_name=batch)
            continue
        df["series_id"] = series_id
        df["source"] = "FRED"
        df["downloaded_at"] = utc_now_iso()
        atomic_write_parquet(df, path)
        first, last = date_range(df)
        record_result("macro_fred", series_id, "FRED", path, "success", len(df), first, last, attempts=attempts, start_date=start_date, batch_name=batch)


def build_treasury_curve(start_date: str, dry_run: bool = False, batch: str = "global") -> None:
    out_path = FULL_ROOT / "raw" / "macro" / "treasury" / "treasury_yield_curve.parquet"
    if dry_run:
        log_event(f"DRY_RUN treasury -> {out_path}")
        return
    series = ["DGS1", "DGS2", "DGS5", "DGS10", "DGS30", "T10Y2Y", "T10Y3M"]
    frames, missing = [], []
    for sid in series:
        path = FULL_ROOT / "raw" / "macro" / "fred" / f"{sid}.parquet"
        if not path.exists():
            missing.append(sid)
            continue
        frames.append(pd.read_parquet(path)[["Date", "value"]].rename(columns={"value": sid}))
    if not frames:
        record_result("macro_treasury", "treasury_yield_curve", "FRED", out_path, "failed", error="no treasury fred files", start_date=start_date, batch_name=batch)
        raise SystemExit("Nessuna serie treasury trovata.")
    merged = reduce(lambda a, b: pd.merge(a, b, on="Date", how="outer"), frames).sort_values("Date")
    merged["source"] = "FRED"
    merged["built_at"] = utc_now_iso()
    atomic_write_parquet(merged, out_path)
    first, last = date_range(merged)
    status = "warning" if missing else "success"
    record_result("macro_treasury", "treasury_yield_curve", "FRED", out_path, status, len(merged), first, last, error=f"missing:{','.join(missing)}" if missing else "", start_date=start_date, batch_name=batch)
    log_event(f"treasury rows={len(merged)} missing={','.join(missing) if missing else 'none'}")


def download_earnings(start_date: str, max_tickers: int | None = None, force: bool = False, dry_run: bool = False, batch_size: int | None = None) -> None:
    try:
        import lxml  # noqa: F401
    except Exception as exc:
        raise SystemExit(f"lxml mancante: installa requirements.txt. Dettaglio: {exc}")
    if dry_run and not universe_path().exists():
        log_event(f"DRY_RUN earnings would use Wikipedia universe max_tickers={max_tickers or 'all'}")
        return
    uni = load_universe(max_tickers)
    batch = batch_name(max_tickers, batch_size)
    limiter = RateLimiter(1.0)
    for i, row in uni.reset_index(drop=True).iterrows():
        ticker = str(row["ticker_yfinance"])
        path = FULL_ROOT / "raw" / "earnings" / f"{ticker}_earnings_dates.parquet"
        log_event(f"earnings {i + 1}/{len(uni)} {ticker}")
        if dry_run:
            continue
        skip, reason, rows, first, last = should_skip(path, force)
        if skip:
            record_result("earnings", ticker, "yfinance", path, "skipped", rows, first, last, skipped_reason=reason, start_date=start_date, batch_name=batch)
            continue
        limiter.wait()
        df, attempts, error = retry(lambda t=ticker: yf.Ticker(t).get_earnings_dates(limit=100))
        if df is None or df.empty:
            record_result("earnings", ticker, "yfinance", path, "failed", attempts=attempts, error=error or "empty", start_date=start_date, batch_name=batch)
            continue
        out = df.reset_index().rename(columns={"Earnings Date": "earnings_date", "EPS Estimate": "eps_estimate", "Reported EPS": "reported_eps", "Surprise(%)": "surprise"})
        if "earnings_date" not in out.columns:
            out = out.rename(columns={out.columns[0]: "earnings_date"})
        out["ticker"] = ticker
        out["source"] = "yfinance"
        out["downloaded_at"] = utc_now_iso()
        atomic_write_parquet(out, path)
        first, last = date_range(out, "earnings_date")
        record_result("earnings", ticker, "yfinance", path, "success", len(out), first, last, attempts=attempts, start_date=start_date, batch_name=batch)


def sec_get_json(url: str, headers: dict[str, str]) -> dict[str, Any]:
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    return resp.json()


def sec_cik_map(headers: dict[str, str]) -> dict[str, str]:
    data = sec_get_json("https://www.sec.gov/files/company_tickers.json", headers)
    return {v["ticker"].upper(): str(v["cik_str"]).zfill(10) for v in data.values()}


def download_sec_data(start_date: str, max_tickers: int | None = None, force: bool = False, dry_run: bool = False, batch_size: int | None = None) -> None:
    load_env()
    user_agent = os.environ.get("SEC_USER_AGENT")
    if not user_agent:
        raise SystemExit("SEC_USER_AGENT mancante: inserisci in .env SEC_USER_AGENT=PaperBot/1.0 tuaemail@example.com oppure usa --skip-sec.")
    if dry_run and not universe_path().exists():
        log_event(f"DRY_RUN sec would use Wikipedia universe max_tickers={max_tickers or 'all'}")
        return
    uni = load_universe(max_tickers)
    batch = batch_name(max_tickers, batch_size)
    headers = {"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate", "Accept": "application/json"}
    if dry_run:
        log_event(f"DRY_RUN sec tickers={len(uni)}")
        return
    mapping, _, err = retry(lambda: sec_cik_map(headers), base_sleep=2.0, cooldown=60)
    if not mapping:
        raise SystemExit(f"SEC ticker map fallita: {err}")
    limiter = RateLimiter(0.25)
    for i, row in uni.reset_index(drop=True).iterrows():
        ticker = str(row["ticker_yfinance"])
        cik = mapping.get(ticker.replace("-", ".").upper()) or mapping.get(ticker.upper())
        log_event(f"sec {i + 1}/{len(uni)} {ticker}")
        if not cik:
            for kind in ["submissions", "companyfacts"]:
                path = FULL_ROOT / "raw" / "sec" / kind / f"{ticker}_{kind}.json"
                record_result(f"sec_{kind}", ticker, "SEC", path, "failed", error="CIK not found", start_date=start_date, batch_name=batch)
            continue
        jobs = [
            ("submissions", FULL_ROOT / "raw" / "sec" / "submissions" / f"{ticker}_submissions.json", f"https://data.sec.gov/submissions/CIK{cik}.json"),
            ("companyfacts", FULL_ROOT / "raw" / "sec" / "companyfacts" / f"{ticker}_companyfacts.json", f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"),
        ]
        for kind, path, url in jobs:
            skip, reason, rows, first, last = should_skip(path, force)
            if skip:
                record_result(f"sec_{kind}", ticker, "SEC", path, "skipped", rows, first, last, skipped_reason=reason, start_date=start_date, batch_name=batch)
                continue
            limiter.wait()
            data, attempts, error = retry(lambda u=url: sec_get_json(u, headers), base_sleep=2.0, cooldown=60)
            if not data:
                record_result(f"sec_{kind}", ticker, "SEC", path, "failed", attempts=attempts, error=error or "empty", start_date=start_date, batch_name=batch)
                continue
            atomic_write_json(data, path)
            record_result(f"sec_{kind}", ticker, "SEC", path, "success", 1, attempts=attempts, start_date=start_date, batch_name=batch)


def build_breadth(start_date: str, max_tickers: int | None = None, dry_run: bool = False, batch_size: int | None = None) -> None:
    out_path = FULL_ROOT / "raw" / "breadth" / "market_breadth_daily.parquet"
    batch = batch_name(max_tickers, batch_size)
    if dry_run:
        log_event(f"DRY_RUN breadth -> {out_path}")
        return
    uni = load_universe(max_tickers)
    frames = []
    for ticker in uni["ticker_yfinance"].astype(str):
        path = FULL_ROOT / "raw" / "equities" / ticker / "history.parquet"
        if not path.exists():
            continue
        df = pd.read_parquet(path)
        if "Date" not in df.columns or "Close" not in df.columns:
            continue
        df = df[["Date", "Close", "ticker"]].copy()
        df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
        df = df.sort_values("Date")
        close = pd.to_numeric(df["Close"], errors="coerce")
        df["ret1"] = close.pct_change()
        df["ret5"] = close.pct_change(5)
        df["sma20"] = close.rolling(20).mean()
        df["sma50"] = close.rolling(50).mean()
        df["sma200"] = close.rolling(200).mean()
        df["high20"] = close.rolling(20).max()
        df["low20"] = close.rolling(20).min()
        df["high252"] = close.rolling(252).max()
        df["low252"] = close.rolling(252).min()
        frames.append(df)
    if not frames:
        record_result("breadth", "FULL", "local_equities", out_path, "failed", error="no equity history", start_date=start_date, batch_name=batch)
        raise SystemExit("Nessuno storico equity per breadth.")
    all_df = pd.concat(frames, ignore_index=True)
    rows = []
    for d, g in all_df.groupby("Date"):
        ret1, ret5 = g["ret1"], g["ret5"]
        adv, dec = (ret1 > 0).sum(), (ret1 < 0).sum()
        rows.append({
            "Date": d,
            "ticker_count": g["ticker"].nunique(),
            "pct_positive_1d": float((ret1 > 0).mean()),
            "pct_positive_5d": float((ret5 > 0).mean()),
            "pct_above_sma20": float((g["Close"] > g["sma20"]).mean()),
            "pct_above_sma50": float((g["Close"] > g["sma50"]).mean()),
            "pct_above_sma200": float((g["Close"] > g["sma200"]).mean()),
            "equal_weight_market_return_1d": float(ret1.mean()),
            "equal_weight_market_return_5d": float(ret5.mean()),
            "median_return_1d": float(ret1.median()),
            "median_return_5d": float(ret5.median()),
            "advance_decline_ratio": float(adv / dec) if dec else float(adv),
            "new_highs_20d": int((g["Close"] >= g["high20"]).sum()),
            "new_lows_20d": int((g["Close"] <= g["low20"]).sum()),
            "new_highs_252d": int((g["Close"] >= g["high252"]).sum()),
            "new_lows_252d": int((g["Close"] <= g["low252"]).sum()),
        })
    out = pd.DataFrame(rows).sort_values("Date")
    out["source"] = "FULL_equity_history"
    out["built_at"] = utc_now_iso()
    atomic_write_parquet(out, out_path)
    first, last = date_range(out)
    record_result("breadth", "FULL", "local_equities", out_path, "success", len(out), first, last, start_date=start_date, batch_name=batch)
    log_event(f"breadth rows={len(out)} {first}..{last}")


def validate_raw_data(max_tickers: int | None = None) -> None:
    uni = load_universe(max_tickers)
    rows = []

    def check_parquet(path: Path, group: str, symbol: str) -> None:
        rec = {"group": group, "symbol": symbol, "path": str(path), "exists": path.exists(), "rows": 0, "first_date": "", "last_date": "", "status": "MISSING", "issues": ""}
        if path.exists():
            try:
                df = pd.read_parquet(path)
                rec["rows"] = len(df)
                if "Date" in df.columns:
                    rec["first_date"], rec["last_date"] = date_range(df)
                issues = []
                if df.empty:
                    issues.append("empty")
                for col in ["Open", "High", "Low", "Close", "Adj Close"]:
                    if col in df.columns and (pd.to_numeric(df[col], errors="coerce") < 0).any():
                        issues.append(f"negative_{col}")
                if "Volume" in df.columns and (pd.to_numeric(df["Volume"], errors="coerce") < 0).any():
                    issues.append("negative_volume")
                if {"Open", "High", "Low", "Close"}.issubset(df.columns):
                    h, l = pd.to_numeric(df["High"], errors="coerce"), pd.to_numeric(df["Low"], errors="coerce")
                    o, c = pd.to_numeric(df["Open"], errors="coerce"), pd.to_numeric(df["Close"], errors="coerce")
                    if ((h < l) | (h < o) | (h < c) | (l > o) | (l > c)).any():
                        issues.append("ohlc_incoherent")
                rec["issues"] = ";".join(issues)
                rec["status"] = "WARNING" if issues else "OK"
            except Exception as exc:
                rec["status"] = "FAILED"
                rec["issues"] = sanitize_error(exc)
        rows.append(rec)

    for ticker in uni["ticker_yfinance"].astype(str):
        for name in ["history", "dividends", "splits", "actions", "info", "income_stmt", "balance_sheet", "cashflow", "quarterly_income_stmt", "quarterly_balance_sheet", "quarterly_cashflow", "recommendations", "news"]:
            check_parquet(FULL_ROOT / "raw" / "equities" / ticker / f"{name}.parquet", f"equity_{name}", ticker)
        check_parquet(FULL_ROOT / "raw" / "earnings" / f"{ticker}_earnings_dates.parquet", "earnings", ticker)
    cfg = load_config()
    for sym in cfg.get("benchmark_symbols", []):
        check_parquet(FULL_ROOT / "raw" / "market" / "benchmarks" / f"{normalize_symbol(sym)}.parquet", "market_benchmark", sym)
    for sym in cfg.get("sector_etfs", []):
        check_parquet(FULL_ROOT / "raw" / "sectors" / "etfs" / f"{sym}.parquet", "sector_etf", sym)
    for sid in cfg.get("fred_series", []):
        check_parquet(FULL_ROOT / "raw" / "macro" / "fred" / f"{sid}.parquet", "fred", sid)
    check_parquet(FULL_ROOT / "raw" / "breadth" / "market_breadth_daily.parquet", "breadth", "FULL")
    report = pd.DataFrame(rows)
    report.to_csv(FULL_ROOT / "reports" / "data_quality_report.csv", index=False)
    coverage = report.groupby("group").agg(total=("symbol", "count"), ok=("status", lambda s: int((s == "OK").sum())), warning=("status", lambda s: int((s == "WARNING").sum())), missing=("status", lambda s: int((s == "MISSING").sum())), failed=("status", lambda s: int((s == "FAILED").sum()))).reset_index()
    coverage.to_csv(FULL_ROOT / "reports" / "source_coverage_report.csv", index=False)
    log_event(f"validated rows={len(report)} ok={(report['status'] == 'OK').sum()} missing={(report['status'] == 'MISSING').sum()} failed={(report['status'] == 'FAILED').sum()}")


def read_many(paths: list[Path]) -> pd.DataFrame:
    frames = []
    for path in paths:
        if path.exists():
            try:
                df = pd.read_parquet(path)
                if "Date" not in df.columns and "index" in df.columns:
                    df = df.rename(columns={"index": "Date"})
                frames.append(df)
            except Exception as exc:
                log_event(f"unreadable {path}: {sanitize_error(exc)}", "WARNING")
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def build_combined_dataset(max_tickers: int | None = None) -> None:
    uni = load_universe(max_tickers)
    cfg = load_config()
    equity = read_many([FULL_ROOT / "raw" / "equities" / str(t) / "history.parquet" for t in uni["ticker_yfinance"].astype(str)])
    if not equity.empty:
        equity["Date"] = pd.to_datetime(equity["Date"]).dt.tz_localize(None)
        equity = equity.sort_values(["ticker", "Date"])
        atomic_write_parquet(equity, FULL_ROOT / "processed" / "combined_equity_prices.parquet")
    market_paths = []
    for folder, key in [("benchmarks", "benchmark_symbols"), ("indices", "index_symbols"), ("volatility", "volatility_symbols"), ("bonds", "bond_symbols"), ("commodities", "commodity_symbols")]:
        market_paths.extend(FULL_ROOT / "raw" / "market" / folder / f"{normalize_symbol(s)}.parquet" for s in cfg.get(key, []))
    market = read_many(market_paths)
    if not market.empty:
        market["Date"] = pd.to_datetime(market["Date"]).dt.tz_localize(None)
        market = market.sort_values(["symbol", "Date"])
        atomic_write_parquet(market, FULL_ROOT / "processed" / "combined_market_data.parquet")
    sectors = read_many([FULL_ROOT / "raw" / "sectors" / "etfs" / f"{s}.parquet" for s in cfg.get("sector_etfs", [])])
    if not sectors.empty:
        sectors["Date"] = pd.to_datetime(sectors["Date"]).dt.tz_localize(None)
        sectors = sectors.sort_values(["symbol", "Date"])
        atomic_write_parquet(sectors, FULL_ROOT / "processed" / "combined_sector_data.parquet")
    macro_paths = [FULL_ROOT / "raw" / "macro" / "fred" / f"{s}.parquet" for s in cfg.get("fred_series", [])]
    macro_paths.append(FULL_ROOT / "raw" / "macro" / "treasury" / "treasury_yield_curve.parquet")
    macro = read_many(macro_paths)
    if not macro.empty and "Date" in macro.columns:
        macro["Date"] = pd.to_datetime(macro["Date"]).dt.tz_localize(None)
        atomic_write_parquet(macro.sort_values("Date"), FULL_ROOT / "processed" / "combined_macro_data.parquet")
    log_event(f"combined equity={len(equity)} market={len(market)} sectors={len(sectors)} macro={len(macro)}")


def create_targets() -> None:
    prices_path = FULL_ROOT / "processed" / "combined_equity_prices.parquet"
    if not prices_path.exists():
        raise SystemExit("combined_equity_prices.parquet mancante.")
    px = pd.read_parquet(prices_path).sort_values(["ticker", "Date"])
    px["Date"] = pd.to_datetime(px["Date"]).dt.tz_localize(None)
    frames = []
    for _, g in px.groupby("ticker", sort=False):
        g = g.sort_values("Date").copy()
        close = pd.to_numeric(g["Close"], errors="coerce")
        for h in [1, 5, 10, 20]:
            g[f"future_return_{h}d"] = close.shift(-h) / close - 1.0
        frames.append(g[["Date", "ticker", "future_return_1d", "future_return_5d", "future_return_10d", "future_return_20d"]])
    targets = pd.concat(frames, ignore_index=True)
    spy = pd.DataFrame()
    market_path = FULL_ROOT / "processed" / "combined_market_data.parquet"
    if market_path.exists():
        market = pd.read_parquet(market_path)
        spy = market[market.get("symbol", "") == "SPY"].copy()
    if not spy.empty:
        spy["Date"] = pd.to_datetime(spy["Date"]).dt.tz_localize(None)
        spy = spy.sort_values("Date")
        close = pd.to_numeric(spy["Close"], errors="coerce")
        spy["spy_future_return_5d"] = close.shift(-5) / close - 1.0
        targets = targets.merge(spy[["Date", "spy_future_return_5d"]], on="Date", how="left")
    else:
        targets["spy_future_return_5d"] = pd.NA
    targets["excess_return_5d"] = targets["future_return_5d"] - targets["spy_future_return_5d"]
    valid = targets["future_return_5d"].notna() & targets["excess_return_5d"].notna()
    targets["daily_excess_rank_pct_5d"] = pd.NA
    targets.loc[valid, "daily_excess_rank_pct_5d"] = targets.loc[valid].groupby("Date")["excess_return_5d"].rank(pct=True)
    targets["daily_excess_rank_pct_5d"] = pd.to_numeric(targets["daily_excess_rank_pct_5d"], errors="coerce")
    targets["target_top_20pct_5d"] = pd.Series(pd.NA, index=targets.index, dtype="Int64")
    targets["target_bottom_20pct_5d"] = pd.Series(pd.NA, index=targets.index, dtype="Int64")
    targets.loc[valid, "target_top_20pct_5d"] = (targets.loc[valid, "daily_excess_rank_pct_5d"] >= 0.80).astype("Int64")
    targets.loc[valid, "target_bottom_20pct_5d"] = (targets.loc[valid, "daily_excess_rank_pct_5d"] <= 0.20).astype("Int64")
    targets["target_buy_hold_sell_5d"] = pd.Series(pd.NA, index=targets.index, dtype="string")
    targets.loc[valid, "target_buy_hold_sell_5d"] = "HOLD"
    targets.loc[valid & (targets["daily_excess_rank_pct_5d"] >= 0.80), "target_buy_hold_sell_5d"] = "BUY"
    targets.loc[valid & (targets["daily_excess_rank_pct_5d"] <= 0.20), "target_buy_hold_sell_5d"] = "SELL"
    atomic_write_parquet(targets, FULL_ROOT / "targets" / "targets.parquet")
    dist = targets["target_buy_hold_sell_5d"].astype("string").fillna("NA").value_counts().reset_index()
    dist.columns = ["target", "rows"]
    dist.to_csv(FULL_ROOT / "reports" / "target_report.csv", index=False)
    log_event(f"targets rows={len(targets)}")


def wide_by_symbol(df: pd.DataFrame, symbols: list[str], cols: dict[str, str]) -> pd.DataFrame:
    out = None
    for sym in symbols:
        g = df[df["symbol"] == sym].copy()
        if g.empty:
            continue
        g["Date"] = pd.to_datetime(g["Date"]).dt.tz_localize(None)
        keep = ["Date"] + [c for c in cols if c in g.columns]
        g = g[keep].rename(columns={c: f"{cols[c]}_{sym.lower().replace('^', 'idx_')}" for c in cols if c in g.columns})
        out = g if out is None else out.merge(g, on="Date", how="outer")
    return out if out is not None else pd.DataFrame(columns=["Date"])


def build_macro_wide(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=["Date"])
    m = pd.read_parquet(path)
    if "series_id" in m.columns and "value" in m.columns:
        m["Date"] = pd.to_datetime(m["Date"]).dt.tz_localize(None).astype("datetime64[ns]")
        wide = m.pivot_table(index="Date", columns="series_id", values="value", aggfunc="last").sort_index()
        wide = wide.ffill()
        return wide.reset_index().sort_values("Date")
    return pd.DataFrame(columns=["Date"])


def ticker_sector_map() -> dict[str, str]:
    uni = load_universe(None)
    mapping = {}
    rows = []
    for _, row in uni.iterrows():
        ticker = str(row["ticker_yfinance"])
        sector = str(row.get("sector", ""))
        etf = SECTOR_ETF_BY_SECTOR.get(sector, "SPY")
        if etf == "SPY":
            rows.append({"ticker": ticker, "sector": sector, "sector_etf": etf, "warning": "fallback_spy"})
        else:
            rows.append({"ticker": ticker, "sector": sector, "sector_etf": etf, "warning": ""})
        mapping[ticker] = etf
    pd.DataFrame(rows).to_csv(FULL_ROOT / "reports" / "sector_mapping_report.csv", index=False)
    return mapping


def create_features() -> None:
    prices_path = FULL_ROOT / "processed" / "combined_equity_prices.parquet"
    if not prices_path.exists():
        raise SystemExit("combined_equity_prices.parquet mancante.")
    cfg = load_config()
    px = pd.read_parquet(prices_path).sort_values(["ticker", "Date"])
    px["Date"] = pd.to_datetime(px["Date"]).dt.tz_localize(None).astype("datetime64[ns]")
    frames = []
    for ticker, g in px.groupby("ticker", sort=False):
        g = g.sort_values("Date").copy()
        close = pd.to_numeric(g["Close"], errors="coerce")
        volume = pd.to_numeric(g.get("Volume", 0), errors="coerce")
        g["daily_return"] = close.pct_change()
        for h in [5, 10, 20, 50]:
            g[f"return_{h}d"] = close.pct_change(h)
        g["volatility_20d"] = g["daily_return"].rolling(20).std()
        g["volatility_50d"] = g["daily_return"].rolling(50).std()
        for w in [20, 50, 200]:
            g[f"sma_{w}"] = close.rolling(w).mean()
            g[f"close_vs_sma_{w}"] = close / g[f"sma_{w}"] - 1.0
        g["volume_sma_20"] = volume.rolling(20).mean()
        g["volume_ratio_20"] = volume / g["volume_sma_20"]
        g["dollar_volume"] = close * volume
        frames.append(g)
    feat = pd.concat(frames, ignore_index=True)
    market_path = FULL_ROOT / "processed" / "combined_market_data.parquet"
    if market_path.exists():
        market = pd.read_parquet(market_path)
        market["Date"] = pd.to_datetime(market["Date"]).dt.tz_localize(None).astype("datetime64[ns]")
        rel = wide_by_symbol(market, ["SPY", "QQQ", "^VIX"], {"Close": "close"})
        if not rel.empty:
            rel = rel.sort_values("Date")
            for base in ["close_spy", "close_qqq", "close_idx_vix"]:
                if base in rel.columns:
                    rel[f"{base}_return_5d"] = rel[base].pct_change(5)
                    rel[f"{base}_return_20d"] = rel[base].pct_change(20)
            if "close_idx_vix" in rel.columns:
                rel["vix_close"] = rel["close_idx_vix"]
                rel["vix_return_5d"] = rel["close_idx_vix_return_5d"]
                rel["vix_sma_20"] = rel["close_idx_vix"].rolling(20).mean()
                rel["vix_regime_high"] = (rel["close_idx_vix"] > rel["vix_sma_20"]).astype(float)
            feat = feat.merge(rel, on="Date", how="left")
            if "close_spy_return_5d" in feat.columns:
                feat["return_5d_vs_spy"] = feat["return_5d"] - feat["close_spy_return_5d"]
                feat["return_20d_vs_spy"] = feat["return_20d"] - feat["close_spy_return_20d"]
                feat["volatility_20d_vs_spy"] = feat["volatility_20d"] - feat.groupby("ticker")["close_spy_return_5d"].transform(lambda s: s.rolling(20).std())
                feat["beta_proxy_60d_vs_spy"] = feat.groupby("ticker", group_keys=False).apply(lambda g: g["daily_return"].rolling(60).cov(g["close_spy_return_5d"]) / g["close_spy_return_5d"].rolling(60).var()).reset_index(level=0, drop=True)
            if "close_qqq_return_5d" in feat.columns:
                feat["return_5d_vs_qqq"] = feat["return_5d"] - feat["close_qqq_return_5d"]
                feat["return_20d_vs_qqq"] = feat["return_20d"] - feat["close_qqq_return_20d"]
    sector_path = FULL_ROOT / "processed" / "combined_sector_data.parquet"
    if sector_path.exists():
        sectors = pd.read_parquet(sector_path)
        sectors["Date"] = pd.to_datetime(sectors["Date"]).dt.tz_localize(None).astype("datetime64[ns]")
        mapping = ticker_sector_map()
        sector_rows = []
        for ticker in feat["ticker"].dropna().astype(str).unique():
            etf = mapping.get(ticker, "SPY")
            s = sectors[sectors["symbol"] == etf].sort_values("Date").copy()
            if s.empty:
                continue
            s["ticker"] = ticker
            close = pd.to_numeric(s["Close"], errors="coerce")
            s["sector_etf_return_5d"] = close.pct_change(5)
            s["sector_etf_return_20d"] = close.pct_change(20)
            sector_rows.append(s[["Date", "ticker", "sector_etf_return_5d", "sector_etf_return_20d"]])
        if sector_rows:
            sm = pd.concat(sector_rows, ignore_index=True)
            feat = feat.merge(sm, on=["Date", "ticker"], how="left")
            feat["return_5d_vs_sector"] = feat["return_5d"] - feat["sector_etf_return_5d"]
            feat["return_20d_vs_sector"] = feat["return_20d"] - feat["sector_etf_return_20d"]
            feat["sector_vs_spy_20d"] = feat["sector_etf_return_20d"] - feat.get("close_spy_return_20d", np.nan)
    macro = build_macro_wide(FULL_ROOT / "processed" / "combined_macro_data.parquet")
    if not macro.empty:
        macro["Date"] = pd.to_datetime(macro["Date"]).dt.tz_localize(None).astype("datetime64[ns]")
        feat["Date"] = pd.to_datetime(feat["Date"]).dt.tz_localize(None).astype("datetime64[ns]")
        feat = pd.merge_asof(feat.sort_values("Date"), macro.sort_values("Date"), on="Date", direction="backward").sort_values(["ticker", "Date"])
        if {"DGS10", "DGS2"}.issubset(feat.columns):
            feat["yield_curve_10y_2y"] = feat["DGS10"] - feat["DGS2"]
        if {"DGS10", "T10Y3M"}.issubset(feat.columns):
            feat["yield_curve_10y_3m"] = feat["DGS10"] - feat["T10Y3M"]
    breadth_path = FULL_ROOT / "raw" / "breadth" / "market_breadth_daily.parquet"
    if breadth_path.exists():
        breadth = pd.read_parquet(breadth_path)
        breadth["Date"] = pd.to_datetime(breadth["Date"]).dt.tz_localize(None).astype("datetime64[ns]")
        keep = ["Date", "pct_positive_1d", "pct_positive_5d", "pct_above_sma20", "pct_above_sma50", "pct_above_sma200", "equal_weight_market_return_1d", "equal_weight_market_return_5d", "advance_decline_ratio"]
        feat = feat.merge(breadth[[c for c in keep if c in breadth.columns]], on="Date", how="left")
    blocked = {"Date", "ticker", "company_name"}
    candidate = []
    excluded = []
    for c in feat.columns:
        cl = c.lower()
        if c in blocked or "future" in cl or "target" in cl or "label" in cl:
            if c not in {"Date", "ticker"}:
                excluded.append({"feature": c, "nan_ratio": "", "included_in_feature_columns": False, "excluded_reason": "blocked_name"})
            continue
        if pd.api.types.is_numeric_dtype(feat[c]):
            candidate.append(c)
        else:
            excluded.append({"feature": c, "nan_ratio": "", "included_in_feature_columns": False, "excluded_reason": "non_numeric"})
    feat_out = feat[["Date", "ticker"] + candidate].replace([np.inf, -np.inf], np.nan)
    ratios = {c: float(feat_out[c].isna().mean()) for c in candidate}
    max_nan = float(cfg.get("max_nan_ratio_feature", 0.35))
    feature_cols = [c for c in candidate if ratios[c] <= max_nan]
    report_rows = [{"feature": c, "nan_ratio": ratios[c], "included_in_feature_columns": c in feature_cols, "excluded_reason": f"nan_ratio>{max_nan}" if ratios[c] > max_nan else ""} for c in candidate]
    report_rows.extend(excluded)
    atomic_write_parquet(feat_out, FULL_ROOT / "features" / "feature_dataset.parquet")
    (FULL_ROOT / "features" / "feature_columns.json").write_text(json.dumps(feature_cols, indent=2), encoding="utf-8")
    pd.DataFrame(report_rows).to_csv(FULL_ROOT / "reports" / "feature_report.csv", index=False)
    log_event(f"features rows={len(feat_out)} candidate={len(candidate)} selected={len(feature_cols)} excluded={len(candidate) - len(feature_cols)}")


def create_time_splits() -> None:
    cfg = load_config()
    splits = cfg.get("splits", {})
    ranges = {
        "train": (splits.get("train_start", "2000-01-01"), splits.get("train_end", "2018-12-31")),
        "validation": (splits.get("validation_start", "2019-01-01"), splits.get("validation_end", "2021-12-31")),
        "test": (splits.get("test_start", "2022-01-01"), splits.get("test_end", "2024-12-31")),
        "forward": (splits.get("forward_start", "2025-01-01"), date.today().isoformat()),
    }
    features = pd.read_parquet(FULL_ROOT / "features" / "feature_dataset.parquet")
    targets = pd.read_parquet(FULL_ROOT / "targets" / "targets.parquet")
    features["Date"] = pd.to_datetime(features["Date"]).dt.tz_localize(None)
    targets["Date"] = pd.to_datetime(targets["Date"]).dt.tz_localize(None)
    data = features.merge(targets, on=["Date", "ticker"], how="left")
    report = {}
    for name, (start, end) in ranges.items():
        part = data[(data["Date"] >= pd.Timestamp(start)) & (data["Date"] <= pd.Timestamp(end))].copy()
        if name != "forward":
            part = part[part["target_buy_hold_sell_5d"].notna()].copy()
        atomic_write_parquet(part, FULL_ROOT / "ml_ready" / f"{name}.parquet")
        report[name] = {"start": start, "end": end, "rows": int(len(part)), "tickers": int(part["ticker"].nunique()) if not part.empty else 0, "first_date": part["Date"].min().date().isoformat() if not part.empty else "", "last_date": part["Date"].max().date().isoformat() if not part.empty else ""}
    metadata = {"splits": report, "created_for": "FULL_DATASET", "survivorship_bias_warning": "Universe uses current S&P 500 constituents from Wikipedia.", "note": "No model training or backtest executed."}
    (FULL_ROOT / "ml_ready" / "dataset_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (FULL_ROOT / "reports" / "split_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    log_event("splits " + " ".join(f"{k}={v['rows']}" for k, v in report.items()))


def final_health_check() -> str:
    issues, warnings = [], ["survivorship_bias: current S&P 500 constituents only"]
    required = [
        FULL_ROOT / "universe" / "sp500_current_constituents.csv",
        FULL_ROOT / "processed" / "combined_equity_prices.parquet",
        FULL_ROOT / "targets" / "targets.parquet",
        FULL_ROOT / "features" / "feature_dataset.parquet",
        FULL_ROOT / "features" / "feature_columns.json",
        FULL_ROOT / "ml_ready" / "train.parquet",
        FULL_ROOT / "ml_ready" / "validation.parquet",
        FULL_ROOT / "ml_ready" / "test.parquet",
        FULL_ROOT / "ml_ready" / "forward.parquet",
    ]
    for p in required:
        if not p.exists():
            issues.append(f"missing {p}")
    feature_cols: list[str] = []
    if (FULL_ROOT / "features" / "feature_columns.json").exists():
        feature_cols = json.loads((FULL_ROOT / "features" / "feature_columns.json").read_text(encoding="utf-8"))
        leak = [c for c in feature_cols if "future" in c.lower() or "target" in c.lower()]
        if leak:
            issues.append(f"leakage columns in feature_columns: {leak}")
    if (FULL_ROOT / "features" / "feature_dataset.parquet").exists() and feature_cols:
        feat = pd.read_parquet(FULL_ROOT / "features" / "feature_dataset.parquet", columns=["Date", "ticker"] + feature_cols)
        ratios = feat[feature_cols].isna().mean()
        high = ratios[ratios > float(load_config().get("max_nan_ratio_feature", 0.35))]
        if not high.empty:
            issues.append(f"features over nan threshold: {high.to_dict()}")
    split_rows, split_ranges, target_dist, target_nan = {}, {}, {}, {}
    for name in ["train", "validation", "test", "forward"]:
        path = FULL_ROOT / "ml_ready" / f"{name}.parquet"
        if not path.exists():
            continue
        df = pd.read_parquet(path)
        split_rows[name] = int(len(df))
        if not df.empty:
            df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
            split_ranges[name] = [df["Date"].min().date().isoformat(), df["Date"].max().date().isoformat()]
            target_nan[name] = int(df["target_buy_hold_sell_5d"].isna().sum()) if "target_buy_hold_sell_5d" in df.columns else -1
            if name != "forward" and target_nan[name] != 0:
                issues.append(f"{name} target NaN count {target_nan[name]}")
            if "target_buy_hold_sell_5d" in df.columns:
                counts = df["target_buy_hold_sell_5d"].astype("string").fillna("NA").value_counts()
                target_dist[name] = {str(k): int(v) for k, v in counts.items()}
    manifest_summary = {}
    if manifest_csv_path().exists():
        m = pd.read_csv(manifest_csv_path())
        manifest_summary = m.groupby("status").size().to_dict()
    status = "FAILED" if issues else ("WARNING" if warnings else "PASS")
    lines = [
        "# Final FULL_DATASET Health Check", "", f"Status: {status}", "",
        "## Survivorship Bias", "Current S&P 500 constituents are used; historical membership changes are not modeled.", "",
        "## Split Rows", json.dumps(split_rows, indent=2), "",
        "## Split Ranges", json.dumps(split_ranges, indent=2), "",
        "## Target NaN", json.dumps(target_nan, indent=2), "",
        "## Target Distribution", json.dumps(target_dist, indent=2), "",
        "## Manifest Summary", json.dumps({str(k): int(v) for k, v in manifest_summary.items()}, indent=2), "",
        "## Issues", "\n".join(f"- {x}" for x in issues) if issues else "- none", "",
        "## Warnings", "\n".join(f"- {x}" for x in warnings) if warnings else "- none", "",
        "Leakage check: " + ("FAILED" if any("leakage" in x for x in issues) else "PASS"),
    ]
    (FULL_ROOT / "reports" / "final_full_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(status)
    return status


def common_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--max-tickers", type=int)
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser
