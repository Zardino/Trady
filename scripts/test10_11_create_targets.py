#!/usr/bin/env python3
from __future__ import annotations

import argparse

import pandas as pd

from test10_config import TEST_ROOT
from ticker_download_utils import atomic_write_parquet


def main() -> int:
    argparse.ArgumentParser().parse_args()
    prices_path = TEST_ROOT / "processed" / "combined_equity_prices.parquet"
    market_path = TEST_ROOT / "processed" / "combined_market_data.parquet"
    if not prices_path.exists():
        raise SystemExit("combined_equity_prices.parquet mancante.")
    px = pd.read_parquet(prices_path).sort_values(["ticker", "Date"])
    px["Date"] = pd.to_datetime(px["Date"]).dt.tz_localize(None)
    rows = []
    for _, g in px.groupby("ticker", sort=False):
        g = g.sort_values("Date").copy()
        close = pd.to_numeric(g["Close"], errors="coerce")
        for h in [1, 5, 10, 20]:
            g[f"future_return_{h}d"] = close.shift(-h) / close - 1.0
        rows.append(g[["Date", "ticker", "future_return_1d", "future_return_5d", "future_return_10d", "future_return_20d"]])
    targets = pd.concat(rows, ignore_index=True)
    spy = pd.DataFrame()
    if market_path.exists():
        market = pd.read_parquet(market_path)
        spy = market[market.get("symbol", "") == "SPY"].copy()
    if not spy.empty:
        spy["Date"] = pd.to_datetime(spy["Date"]).dt.tz_localize(None)
        spy = spy.sort_values("Date")
        spy["spy_future_return_5d"] = pd.to_numeric(spy["Close"], errors="coerce").shift(-5) / pd.to_numeric(spy["Close"], errors="coerce") - 1.0
        targets = targets.merge(spy[["Date", "spy_future_return_5d"]], on="Date", how="left")
    else:
        targets["spy_future_return_5d"] = pd.NA
    targets["excess_return_5d"] = targets["future_return_5d"] - targets["spy_future_return_5d"]
    valid_target = targets["future_return_5d"].notna() & targets["excess_return_5d"].notna()
    targets["daily_excess_rank_pct_5d"] = pd.NA
    targets.loc[valid_target, "daily_excess_rank_pct_5d"] = targets.loc[valid_target].groupby("Date")["excess_return_5d"].rank(pct=True)
    targets["daily_excess_rank_pct_5d"] = pd.to_numeric(targets["daily_excess_rank_pct_5d"], errors="coerce")
    targets["target_top_20pct_5d"] = pd.Series(pd.NA, index=targets.index, dtype="Int64")
    targets.loc[valid_target, "target_top_20pct_5d"] = (targets.loc[valid_target, "daily_excess_rank_pct_5d"] >= 0.80).astype("Int64")
    targets["target_buy_hold_sell_5d"] = pd.Series(pd.NA, index=targets.index, dtype="string")
    targets.loc[valid_target, "target_buy_hold_sell_5d"] = "HOLD"
    targets.loc[valid_target & (targets["daily_excess_rank_pct_5d"] >= 0.80), "target_buy_hold_sell_5d"] = "BUY"
    targets.loc[valid_target & (targets["daily_excess_rank_pct_5d"] <= 0.20), "target_buy_hold_sell_5d"] = "SELL"
    atomic_write_parquet(targets, TEST_ROOT / "targets" / "targets.parquet")
    dist = targets["target_buy_hold_sell_5d"].value_counts(dropna=False).reset_index()
    dist.columns = ["target", "rows"]
    dist.to_csv(TEST_ROOT / "reports" / "target_report.csv", index=False)
    table = "| target | rows |\n|---|---|\n" + "\n".join(f"| {r.target} | {r.rows} |" for r in dist.itertuples(index=False))
    (TEST_ROOT / "reports" / "target_summary.md").write_text(
        "# Target Summary\n\n"
        f"Rows: {len(targets)}\n\n"
        + table
        + "\n\nNote: i future_return sono label e non devono entrare nelle feature.\n",
        encoding="utf-8",
    )
    print(f"targets rows={len(targets)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
