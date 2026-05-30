#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from test10_config import TEST_ROOT, load_test10_config, parse_tickers
from ticker_download_utils import atomic_write_parquet, normalize_symbol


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
                print(f"WARNING unreadable {path}: {exc}")
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tickers")
    args = parser.parse_args()
    cfg = load_test10_config()
    tickers = parse_tickers(args.tickers)

    equity = read_many([TEST_ROOT / "raw" / "equities" / t / "history.parquet" for t in tickers])
    if not equity.empty:
        equity["Date"] = pd.to_datetime(equity["Date"]).dt.tz_localize(None)
        equity = equity.sort_values(["ticker", "Date"])
        atomic_write_parquet(equity, TEST_ROOT / "processed" / "combined_equity_prices.parquet")

    market_paths = []
    for folder, key in [("benchmarks", "benchmark_symbols"), ("indices", "index_symbols"), ("volatility", "volatility_symbols"), ("bonds", "bond_symbols"), ("commodities", "commodity_symbols")]:
        market_paths.extend(TEST_ROOT / "raw" / "market" / folder / f"{normalize_symbol(s)}.parquet" for s in cfg.get(key, []))
    market = read_many(market_paths)
    if not market.empty:
        market["Date"] = pd.to_datetime(market["Date"]).dt.tz_localize(None)
        market = market.sort_values(["symbol", "Date"])
        atomic_write_parquet(market, TEST_ROOT / "processed" / "combined_market_data.parquet")

    sectors = read_many([TEST_ROOT / "raw" / "sectors" / "etfs" / f"{s}.parquet" for s in cfg.get("sector_etfs", [])])
    if not sectors.empty:
        sectors["Date"] = pd.to_datetime(sectors["Date"]).dt.tz_localize(None)
        sectors = sectors.sort_values(["symbol", "Date"])
        atomic_write_parquet(sectors, TEST_ROOT / "processed" / "combined_sector_data.parquet")

    macro_paths = [TEST_ROOT / "raw" / "macro" / "fred" / f"{s}.parquet" for s in cfg.get("fred_series", [])]
    macro_paths.append(TEST_ROOT / "raw" / "macro" / "treasury" / "treasury_yield_curve.parquet")
    macro = read_many(macro_paths)
    if not macro.empty and "Date" in macro.columns:
        macro["Date"] = pd.to_datetime(macro["Date"]).dt.tz_localize(None)
        atomic_write_parquet(macro.sort_values("Date"), TEST_ROOT / "processed" / "combined_macro_data.parquet")

    print(f"combined equity={len(equity)} market={len(market)} sectors={len(sectors)} macro={len(macro)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
