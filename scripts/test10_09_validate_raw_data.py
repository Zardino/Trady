#!/usr/bin/env python3
from __future__ import annotations

import argparse

import pandas as pd

from test10_config import TEST_ROOT, load_test10_config, parse_tickers
from ticker_download_utils import atomic_write_parquet, date_range, ensure_test10_dirs


def check_parquet(path, group, symbol):
    rec = {"group": group, "symbol": symbol, "path": str(path), "exists": path.exists(), "rows": 0, "first_date": "", "last_date": "", "status": "MISSING", "issues": ""}
    if not path.exists():
        return rec
    try:
        df = pd.read_parquet(path)
        rec["rows"] = len(df)
        if "Date" in df.columns:
            rec["first_date"], rec["last_date"] = date_range(df)
        issues = []
        if df.empty:
            issues.append("empty")
        if "Date" in df.columns and df["Date"].duplicated().any() and "ticker" not in df.columns:
            issues.append("duplicate_dates")
        for col in ["Open", "High", "Low", "Close", "Adj Close"]:
            if col in df.columns and (pd.to_numeric(df[col], errors="coerce") < 0).any():
                issues.append(f"negative_{col}")
        if "Volume" in df.columns and (pd.to_numeric(df["Volume"], errors="coerce") < 0).any():
            issues.append("negative_volume")
        if {"Open", "High", "Low", "Close"}.issubset(df.columns):
            h = pd.to_numeric(df["High"], errors="coerce")
            l = pd.to_numeric(df["Low"], errors="coerce")
            o = pd.to_numeric(df["Open"], errors="coerce")
            c = pd.to_numeric(df["Close"], errors="coerce")
            if ((h < l) | (h < o) | (h < c) | (l > o) | (l > c)).any():
                issues.append("ohlc_incoherent")
        rec["issues"] = ";".join(issues)
        rec["status"] = "WARNING" if issues else "OK"
    except Exception as exc:
        rec["status"] = "FAILED"
        rec["issues"] = str(exc)
    return rec


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tickers")
    args = parser.parse_args()
    ensure_test10_dirs()
    cfg = load_test10_config()
    rows = []
    for ticker in parse_tickers(args.tickers):
        for name in ["history", "dividends", "splits", "actions", "info", "income_stmt", "balance_sheet", "cashflow", "quarterly_income_stmt", "quarterly_balance_sheet", "quarterly_cashflow", "recommendations", "news"]:
            rows.append(check_parquet(TEST_ROOT / "raw" / "equities" / ticker / f"{name}.parquet", f"equity_{name}", ticker))
        rows.append(check_parquet(TEST_ROOT / "raw" / "earnings" / f"{ticker}_earnings_dates.parquet", "earnings", ticker))
    for sym in cfg.get("benchmark_symbols", []):
        rows.append(check_parquet(TEST_ROOT / "raw" / "market" / "benchmarks" / f"{sym}.parquet", "market_benchmark", sym))
    for sym in cfg.get("sector_etfs", []):
        rows.append(check_parquet(TEST_ROOT / "raw" / "sectors" / "etfs" / f"{sym}.parquet", "sector_etf", sym))
    for sid in cfg.get("fred_series", []):
        rows.append(check_parquet(TEST_ROOT / "raw" / "macro" / "fred" / f"{sid}.parquet", "fred", sid))
    rows.append(check_parquet(TEST_ROOT / "raw" / "breadth" / "market_breadth_daily.parquet", "breadth", "TEST10"))
    report = pd.DataFrame(rows)
    report.to_csv(TEST_ROOT / "reports" / "data_quality_report.csv", index=False)
    coverage = report.groupby("group").agg(total=("symbol", "count"), ok=("status", lambda s: int((s == "OK").sum())), warning=("status", lambda s: int((s == "WARNING").sum())), missing=("status", lambda s: int((s == "MISSING").sum())), failed=("status", lambda s: int((s == "FAILED").sum()))).reset_index()
    coverage.to_csv(TEST_ROOT / "reports" / "source_coverage_report.csv", index=False)
    print(f"validated rows={len(report)} ok={(report['status'] == 'OK').sum()} warnings={(report['status'] == 'WARNING').sum()} missing={(report['status'] == 'MISSING').sum()} failed={(report['status'] == 'FAILED').sum()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
