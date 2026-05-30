#!/usr/bin/env python3
from __future__ import annotations

import argparse

import pandas as pd

from test10_config import TEST_ROOT, parse_tickers
from ticker_download_utils import atomic_write_parquet, date_range, ensure_test10_dirs, record_result, utc_now_iso


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tickers")
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    ensure_test10_dirs()
    out_path = TEST_ROOT / "raw" / "breadth" / "market_breadth_daily.parquet"
    if args.dry_run:
        print(f"DRY_RUN breadth -> {out_path}")
        return 0
    frames = []
    for ticker in parse_tickers(args.tickers):
        path = TEST_ROOT / "raw" / "equities" / ticker / "history.parquet"
        if not path.exists():
            continue
        df = pd.read_parquet(path)
        if "Date" not in df.columns or "Close" not in df.columns:
            continue
        df = df[["Date", "Close", "ticker"]].copy()
        df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
        df = df.sort_values("Date")
        df["ret1"] = df["Close"].pct_change()
        df["ret5"] = df["Close"].pct_change(5)
        df["sma20"] = df["Close"].rolling(20, min_periods=20).mean()
        df["sma50"] = df["Close"].rolling(50, min_periods=50).mean()
        df["sma200"] = df["Close"].rolling(200, min_periods=200).mean()
        frames.append(df)
    if not frames:
        record_result("breadth", "TEST10", "local_equities", out_path, "failed", error="no equity history", start_date=args.start_date)
        raise SystemExit("Nessuno storico equity disponibile per calcolare breadth.")
    all_df = pd.concat(frames, ignore_index=True)
    rows = []
    for date, g in all_df.groupby("Date"):
        ret1 = g["ret1"]
        ret5 = g["ret5"]
        adv = (ret1 > 0).sum()
        dec = (ret1 < 0).sum()
        rows.append({
            "Date": date,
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
        })
    out = pd.DataFrame(rows).sort_values("Date")
    out["source"] = "TEST10_equity_history"
    out["built_at"] = utc_now_iso()
    atomic_write_parquet(out, out_path)
    first, last = date_range(out)
    record_result("breadth", "TEST10", "local_equities", out_path, "success", len(out), first, last, start_date=args.start_date)
    print(f"breadth rows={len(out)} {first}..{last}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
