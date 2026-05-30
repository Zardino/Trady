#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from risk_phase6_utils import DATA_ROOT, PHASE6_ROOT, config, ensure_dirs, load_context, load_json, log, normalize_ticker, write_json, write_md


def current_universe(ctx) -> pd.DataFrame:
    uni = pd.read_csv(DATA_ROOT / "universe" / "sp500_current_constituents.csv")
    ticker_col = "ticker_yfinance" if "ticker_yfinance" in uni.columns else ("ticker" if "ticker" in uni.columns else uni.columns[0])
    tickers = sorted(uni[ticker_col].dropna().map(normalize_ticker).unique())
    rows = []
    for d in ctx.dates:
        rows.extend({"date": d, "ticker": t, "in_universe": True, "source": "current_universe_proxy", "confidence": "proxy", "notes": "Current S&P 500 list applied backward; not true point-in-time."} for t in tickers)
    return pd.DataFrame(rows)


def availability_proxy(ctx) -> pd.DataFrame:
    spans = ctx.prices.groupby("ticker")["Date"].agg(["min", "max"]).reset_index()
    rows = []
    for d in ctx.dates:
        dd = pd.Timestamp(d)
        elig = spans[(spans["min"] <= dd) & (spans["max"] >= dd)]["ticker"].tolist()
        rows.extend({"date": d, "ticker": t, "in_universe": True, "source": "availability_based_proxy", "confidence": "proxy", "notes": "Ticker eligible only while price data exists in current-survivor dataset; not true index membership."} for t in elig)
    return pd.DataFrame(rows)


def conservative_intersection(ctx) -> pd.DataFrame:
    start, end = pd.Timestamp(min(ctx.dates)), pd.Timestamp(max(ctx.dates))
    spans = ctx.prices.groupby("ticker")["Date"].agg(["min", "max"]).reset_index()
    tickers = sorted(spans[(spans["min"] <= start) & (spans["max"] >= end)]["ticker"].tolist())
    rows = []
    for d in ctx.dates:
        rows.extend({"date": d, "ticker": t, "in_universe": True, "source": "conservative_intersection_proxy", "confidence": "proxy", "notes": "Only current-survivor tickers with data through full test period; not true point-in-time."} for t in tickers)
    return pd.DataFrame(rows)


def main() -> int:
    ensure_dirs()
    log("START build point-in-time/proxy universe", "risk_26_build_point_in_time_universe.log")
    cfg = config()
    ctx = load_context(cfg)
    source_audit = load_json(PHASE6_ROOT / "audit" / "universe_source_audit.json") if (PHASE6_ROOT / "audit" / "universe_source_audit.json").exists() else {}
    true_available = bool(source_audit.get("true_point_in_time_candidate_found", False))
    if true_available:
        # Strictly avoid guessing schema in this first pass; require a human-reviewed PIT file before validation.
        true_available = False
    current = current_universe(ctx)
    avail = availability_proxy(ctx)
    cons = conservative_intersection(ctx)
    point = current.copy()
    point["source"] = "current_universe_proxy"
    point["confidence"] = "proxy_not_true_point_in_time"
    point.to_csv(PHASE6_ROOT / "tables" / "point_in_time_universe.csv", index=False)
    current.to_csv(PHASE6_ROOT / "tables" / "current_universe_proxy.csv", index=False)
    avail.to_csv(PHASE6_ROOT / "tables" / "availability_based_proxy.csv", index=False)
    cons.to_csv(PHASE6_ROOT / "tables" / "conservative_intersection_proxy.csv", index=False)
    summary = []
    for name, df in [("current_universe_proxy", current), ("availability_based_proxy", avail), ("conservative_intersection_proxy", cons)]:
        counts = df.groupby("date")["ticker"].nunique()
        summary.append({"universe_name": name, "true_point_in_time": False, "average_ticker_count": float(counts.mean()), "min_ticker_count": int(counts.min()), "max_ticker_count": int(counts.max()), "dates": int(counts.size)})
    summary_df = pd.DataFrame(summary)
    summary_df.to_csv(PHASE6_ROOT / "tables" / "universe_proxy_summary.csv", index=False)
    audit = {
        "TRUE_POINT_IN_TIME_AVAILABLE": False,
        "mode": "FALLBACK_PROXY_ONLY",
        "point_in_time_universe_file": "SERIOUS_RISK_PHASE6/tables/point_in_time_universe.csv",
        "proxy_files": ["current_universe_proxy.csv", "availability_based_proxy.csv", "conservative_intersection_proxy.csv"],
        "warning": "No proxy is treated as a true historical S&P 500 membership file.",
    }
    write_json(audit, PHASE6_ROOT / "audit" / "point_in_time_universe_build.json")
    report = [
        "# Point-In-Time Universe Build",
        "",
        "TRUE_POINT_IN_TIME_AVAILABLE: **false**",
        "",
        "No true point-in-time membership file was used. The generated universes are explicit proxies only.",
        "",
        "```csv",
        summary_df.to_csv(index=False).strip(),
        "```",
    ]
    write_md(report, PHASE6_ROOT / "reports" / "point_in_time_universe_build.md")
    log("DONE build point-in-time/proxy universe mode=FALLBACK_PROXY_ONLY", "risk_26_build_point_in_time_universe.log")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
