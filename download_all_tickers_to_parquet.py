#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import pandas as pd
import yfinance as yf


def ensure_parquet(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize a DataFrame before parquet write for stable schemas."""
    out = df.copy()
    out.columns = [str(c) for c in out.columns]
    return out


def save_df(df: pd.DataFrame | None, path: Path) -> bool:
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    ensure_parquet(df).to_parquet(path, index=False)
    return True


def save_series(series: pd.Series | None, index_name: str, value_name: str, path: Path) -> bool:
    if series is None or not isinstance(series, pd.Series) or series.empty:
        return False
    df = series.rename(value_name).reset_index().rename(columns={"index": index_name})
    return save_df(df, path)


def with_retries(callable_obj, retries: int = 3, delay: float = 1.5):
    last_exc = None
    for attempt in range(1, retries + 1):
        try:
            return callable_obj()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < retries:
                time.sleep(delay * attempt)
    raise last_exc  # type: ignore[misc]


def fetch_one_ticker(symbol: str, out_dir: Path, period: str, interval: str) -> dict[str, Any]:
    ticker = yf.Ticker(symbol)
    result: dict[str, Any] = {
        "ticker": symbol,
        "saved_files": 0,
        "errors": [],
    }

    def section(name: str, fn):
        try:
            return with_retries(fn)
        except Exception as exc:  # noqa: BLE001
            result["errors"].append(f"{name}: {exc}")
            return None

    info = section("info", lambda: ticker.get_info())
    if isinstance(info, dict) and info:
        info_df = pd.json_normalize(info)
        if save_df(info_df, out_dir / "info.parquet"):
            result["saved_files"] += 1

    hist = section(
        "history",
        lambda: ticker.history(period=period, interval=interval, auto_adjust=False, actions=True),
    )
    if isinstance(hist, pd.DataFrame) and not hist.empty:
        hist_df = hist.reset_index()
        if save_df(hist_df, out_dir / "history.parquet"):
            result["saved_files"] += 1

    actions = section("actions", lambda: ticker.actions)
    if isinstance(actions, pd.DataFrame) and not actions.empty:
        actions_df = actions.reset_index()
        if save_df(actions_df, out_dir / "actions.parquet"):
            result["saved_files"] += 1

    dividends = section("dividends", lambda: ticker.dividends)
    if save_series(dividends, "date", "dividend", out_dir / "dividends.parquet"):
        result["saved_files"] += 1

    splits = section("splits", lambda: ticker.splits)
    if save_series(splits, "date", "split", out_dir / "splits.parquet"):
        result["saved_files"] += 1

    recommendations = section("recommendations", lambda: ticker.recommendations)
    if isinstance(recommendations, pd.DataFrame) and not recommendations.empty:
        rec_df = recommendations.reset_index()
        if save_df(rec_df, out_dir / "recommendations.parquet"):
            result["saved_files"] += 1

    quarterly_income_stmt = section("quarterly_income_stmt", lambda: ticker.quarterly_income_stmt)
    if isinstance(quarterly_income_stmt, pd.DataFrame) and not quarterly_income_stmt.empty:
        q_inc = quarterly_income_stmt.T.reset_index().rename(columns={"index": "period"})
        if save_df(q_inc, out_dir / "quarterly_income_stmt.parquet"):
            result["saved_files"] += 1

    income_stmt = section("income_stmt", lambda: ticker.income_stmt)
    if isinstance(income_stmt, pd.DataFrame) and not income_stmt.empty:
        inc = income_stmt.T.reset_index().rename(columns={"index": "period"})
        if save_df(inc, out_dir / "income_stmt.parquet"):
            result["saved_files"] += 1

    quarterly_balance_sheet = section("quarterly_balance_sheet", lambda: ticker.quarterly_balance_sheet)
    if isinstance(quarterly_balance_sheet, pd.DataFrame) and not quarterly_balance_sheet.empty:
        q_bs = quarterly_balance_sheet.T.reset_index().rename(columns={"index": "period"})
        if save_df(q_bs, out_dir / "quarterly_balance_sheet.parquet"):
            result["saved_files"] += 1

    balance_sheet = section("balance_sheet", lambda: ticker.balance_sheet)
    if isinstance(balance_sheet, pd.DataFrame) and not balance_sheet.empty:
        bs = balance_sheet.T.reset_index().rename(columns={"index": "period"})
        if save_df(bs, out_dir / "balance_sheet.parquet"):
            result["saved_files"] += 1

    quarterly_cashflow = section("quarterly_cashflow", lambda: ticker.quarterly_cashflow)
    if isinstance(quarterly_cashflow, pd.DataFrame) and not quarterly_cashflow.empty:
        q_cf = quarterly_cashflow.T.reset_index().rename(columns={"index": "period"})
        if save_df(q_cf, out_dir / "quarterly_cashflow.parquet"):
            result["saved_files"] += 1

    cashflow = section("cashflow", lambda: ticker.cashflow)
    if isinstance(cashflow, pd.DataFrame) and not cashflow.empty:
        cf = cashflow.T.reset_index().rename(columns={"index": "period"})
        if save_df(cf, out_dir / "cashflow.parquet"):
            result["saved_files"] += 1

    earnings_dates = section("earnings_dates", lambda: ticker.get_earnings_dates(limit=48))
    if isinstance(earnings_dates, pd.DataFrame) and not earnings_dates.empty:
        ed = earnings_dates.reset_index()
        if save_df(ed, out_dir / "earnings_dates.parquet"):
            result["saved_files"] += 1

    news = section("news", lambda: ticker.news)
    if isinstance(news, list) and news:
        news_df = pd.json_normalize(news)
        if save_df(news_df, out_dir / "news.parquet"):
            result["saved_files"] += 1

    if result["saved_files"] == 0 and not result["errors"]:
        result["errors"].append("No datasets returned by provider")

    return result


def discover_tickers(base_dir: Path) -> list[str]:
    return sorted([p.name for p in base_dir.iterdir() if p.is_dir()])


def main() -> None:
    parser = argparse.ArgumentParser(description="Download market/fundamental data for each ticker folder and save parquet files")
    parser.add_argument("--base-dir", default="AZIONI", help="Base directory that contains one folder per ticker")
    parser.add_argument("--period", default="max", help="History period for prices (yfinance period)")
    parser.add_argument("--interval", default="1d", help="History interval for prices (yfinance interval)")
    parser.add_argument("--workers", type=int, default=4, help="Parallel workers")
    parser.add_argument("--limit", type=int, default=0, help="Optional limit for test runs (0 = all)")
    args = parser.parse_args()

    base_dir = Path(args.base_dir)
    if not base_dir.exists() or not base_dir.is_dir():
        raise SystemExit(f"Base directory not found: {base_dir}")

    tickers = discover_tickers(base_dir)
    if args.limit > 0:
        tickers = tickers[: args.limit]

    started = time.time()
    results: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as executor:
        future_map = {
            executor.submit(fetch_one_ticker, symbol, base_dir / symbol, args.period, args.interval): symbol
            for symbol in tickers
        }
        for future in as_completed(future_map):
            symbol = future_map[future]
            try:
                result = future.result()
            except Exception as exc:  # noqa: BLE001
                result = {"ticker": symbol, "saved_files": 0, "errors": [f"fatal: {exc}"]}
            results.append(result)
            errs = len(result.get("errors", []))
            print(f"[{symbol}] files={result.get('saved_files', 0)} errors={errs}")

    summary_df = pd.DataFrame(results).sort_values("ticker").reset_index(drop=True)
    summary_path = base_dir / "_download_summary.parquet"
    summary_df.to_parquet(summary_path, index=False)

    stats = {
        "tickers": len(tickers),
        "tickers_with_files": int((summary_df["saved_files"] > 0).sum()),
        "total_saved_files": int(summary_df["saved_files"].sum()),
        "tickers_with_errors": int(summary_df["errors"].apply(lambda x: len(x) > 0).sum()),
        "elapsed_seconds": round(time.time() - started, 2),
    }

    stats_path = base_dir / "_download_stats.json"
    stats_path.write_text(json.dumps(stats, indent=2), encoding="utf-8")

    print("\\nDone")
    print(json.dumps(stats, indent=2))
    print(f"Summary parquet: {summary_path}")
    print(f"Stats json: {stats_path}")


if __name__ == "__main__":
    main()
