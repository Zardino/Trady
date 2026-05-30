#!/usr/bin/env python3
from __future__ import annotations

import os

import pandas as pd

from download_utils import DATA_ROOT, ROOT, atomic_write_parquet, date_range_from_df, log_event, parse_common_args, update_manifest, utc_now_iso


def run(start_date: str = "2000-01-01", end_date: str | None = None, force: bool = False, dry_run: bool = False, limit: int = 0) -> None:
    out = DATA_ROOT / "breadth" / "market_breadth_daily.parquet"
    if out.exists() and not force:
        df = pd.read_parquet(out)
        first, last = date_range_from_df(df)
        update_manifest({
            "dataset_group": "market_breadth", "symbol": "US_equities", "source": "AZIONI_history",
            "start_date": start_date, "end_date": end_date or "auto_today", "status": "skipped", "rows": len(df),
            "first_date": first, "last_date": last, "file_path": str(out), "downloaded_at": utc_now_iso(),
            "skipped_reason": "existing",
        })
        log_event("SKIP breadth: existing", "breadth.log")
        return
    if dry_run:
        log_event(f"DRY-RUN would build market breadth -> {out}", "breadth.log")
        return
    frames = []
    tickers = [p for p in (ROOT / "AZIONI").iterdir() if p.is_dir()]
    if limit:
        tickers = tickers[:limit]
    for folder in tickers:
        path = folder / "history.parquet"
        if not path.exists():
            continue
        try:
            df = pd.read_parquet(path, columns=["Date", "Adj Close"])
            df["ticker"] = folder.name
            frames.append(df)
        except Exception as exc:
            log_event(f"WARNING breadth read failed {folder.name}: {exc}", "breadth.log", "WARNING")
    if not frames:
        log_event("FAILED breadth: no equity history", "breadth.log", "ERROR")
        return
    px = pd.concat(frames, ignore_index=True)
    px["Date"] = pd.to_datetime(px["Date"], errors="coerce").dt.tz_localize(None).dt.normalize()
    px = px.dropna(subset=["Date", "Adj Close"])
    px = px[px["Date"] >= pd.Timestamp(start_date)]
    px = px.sort_values(["ticker", "Date"])
    g = px.groupby("ticker", group_keys=False)
    px["ret_1d"] = g["Adj Close"].pct_change()
    px["ret_5d"] = g["Adj Close"].pct_change(5)
    for n in [20, 50, 200]:
        px[f"sma{n}"] = g["Adj Close"].rolling(n, min_periods=n).mean().reset_index(level=0, drop=True)
        px[f"above_sma{n}"] = px["Adj Close"] > px[f"sma{n}"]
    px["high20"] = g["Adj Close"].rolling(20, min_periods=20).max().reset_index(level=0, drop=True)
    px["low20"] = g["Adj Close"].rolling(20, min_periods=20).min().reset_index(level=0, drop=True)
    px["high252"] = g["Adj Close"].rolling(252, min_periods=252).max().reset_index(level=0, drop=True)
    px["low252"] = g["Adj Close"].rolling(252, min_periods=252).min().reset_index(level=0, drop=True)
    px["new_high_20d"] = px["Adj Close"] >= px["high20"]
    px["new_low_20d"] = px["Adj Close"] <= px["low20"]
    px["new_high_52w"] = px["Adj Close"] >= px["high252"]
    px["new_low_52w"] = px["Adj Close"] <= px["low252"]
    by_date = px.groupby("Date")
    up = by_date["ret_1d"].apply(lambda s: (s > 0).sum())
    down = by_date["ret_1d"].apply(lambda s: (s < 0).sum())
    out_df = pd.DataFrame({
        "Date": by_date.size().index,
        "ticker_count": by_date["ticker"].nunique().values,
        "pct_daily_return_positive": by_date["ret_1d"].apply(lambda s: (s > 0).mean()).values,
        "pct_return_5d_positive": by_date["ret_5d"].apply(lambda s: (s > 0).mean()).values,
        "pct_above_sma20": by_date["above_sma20"].mean().values,
        "pct_above_sma50": by_date["above_sma50"].mean().values,
        "pct_above_sma200": by_date["above_sma200"].mean().values,
        "new_highs_20d": by_date["new_high_20d"].sum().values,
        "new_lows_20d": by_date["new_low_20d"].sum().values,
        "new_highs_52w": by_date["new_high_52w"].sum().values,
        "new_lows_52w": by_date["new_low_52w"].sum().values,
        "advance_decline_ratio": (up / down.replace(0, pd.NA)).values,
        "equal_weight_market_return_1d": by_date["ret_1d"].mean().values,
        "equal_weight_market_return_5d": by_date["ret_5d"].mean().values,
        "median_return_1d": by_date["ret_1d"].median().values,
        "median_return_5d": by_date["ret_5d"].median().values,
    })
    out_df["source"] = "AZIONI_history"
    out_df["built_at"] = utc_now_iso()
    atomic_write_parquet(out_df, out)
    first, last = date_range_from_df(out_df)
    update_manifest({
        "dataset_group": "market_breadth", "symbol": "US_equities", "source": "AZIONI_history",
        "start_date": start_date, "end_date": end_date or "auto_today", "status": "success", "rows": len(out_df),
        "first_date": first, "last_date": last, "file_path": str(out), "attempts": 0,
        "last_error": "", "downloaded_at": utc_now_iso(), "skipped_reason": "",
    })
    log_event(f"OK breadth: {len(out_df)} rows {first}->{last}", "breadth.log")


def main() -> None:
    parser = parse_common_args("Build daily market breadth from existing equity OHLCV")
    args = parser.parse_args()
    run(args.start_date, args.end_date, args.force, args.dry_run, args.limit)


if __name__ == "__main__":
    main()
