#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from test10_config import SECTOR_ETF_BY_TICKER, TEST_ROOT
from ticker_download_utils import atomic_write_parquet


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


def build_macro_wide(path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=["Date"])
    m = pd.read_parquet(path)
    if "series_id" in m.columns and "value" in m.columns:
        m["Date"] = pd.to_datetime(m["Date"]).dt.tz_localize(None).astype("datetime64[ns]")
        wide = m.pivot_table(index="Date", columns="series_id", values="value", aggfunc="last").sort_index()
        wide = wide.ffill()
        return wide.reset_index().sort_values("Date")
    return pd.DataFrame(columns=["Date"])


def main() -> int:
    argparse.ArgumentParser().parse_args()
    prices_path = TEST_ROOT / "processed" / "combined_equity_prices.parquet"
    if not prices_path.exists():
        raise SystemExit("combined_equity_prices.parquet mancante.")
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

    market_path = TEST_ROOT / "processed" / "combined_market_data.parquet"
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

    sector_path = TEST_ROOT / "processed" / "combined_sector_data.parquet"
    if sector_path.exists():
        sectors = pd.read_parquet(sector_path)
        sectors["Date"] = pd.to_datetime(sectors["Date"]).dt.tz_localize(None).astype("datetime64[ns]")
        sector_rows = []
        for ticker, etf in SECTOR_ETF_BY_TICKER.items():
            s = sectors[sectors["symbol"] == etf].sort_values("Date").copy()
            if s.empty:
                continue
            s["ticker"] = ticker
            s["sector_etf_return_5d"] = pd.to_numeric(s["Close"], errors="coerce").pct_change(5)
            s["sector_etf_return_20d"] = pd.to_numeric(s["Close"], errors="coerce").pct_change(20)
            sector_rows.append(s[["Date", "ticker", "sector_etf_return_5d", "sector_etf_return_20d"]])
        if sector_rows:
            sm = pd.concat(sector_rows, ignore_index=True)
            feat = feat.merge(sm, on=["Date", "ticker"], how="left")
            feat["return_5d_vs_sector"] = feat["return_5d"] - feat["sector_etf_return_5d"]
            feat["return_20d_vs_sector"] = feat["return_20d"] - feat["sector_etf_return_20d"]
            feat["sector_vs_spy_20d"] = feat["sector_etf_return_20d"] - feat.get("close_spy_return_20d", np.nan)

    macro = build_macro_wide(TEST_ROOT / "processed" / "combined_macro_data.parquet")
    if not macro.empty:
        macro["Date"] = pd.to_datetime(macro["Date"]).dt.tz_localize(None).astype("datetime64[ns]")
        feat["Date"] = pd.to_datetime(feat["Date"]).dt.tz_localize(None).astype("datetime64[ns]")
        feat = pd.merge_asof(feat.sort_values("Date"), macro.sort_values("Date"), on="Date", direction="backward").sort_values(["ticker", "Date"])
        if {"DGS10", "DGS2"}.issubset(feat.columns):
            feat["yield_curve_10y_2y"] = feat["DGS10"] - feat["DGS2"]
        if {"DGS10", "T10Y3M"}.issubset(feat.columns):
            feat["yield_curve_10y_3m"] = feat["DGS10"] - feat["T10Y3M"]

    breadth_path = TEST_ROOT / "raw" / "breadth" / "market_breadth_daily.parquet"
    if breadth_path.exists():
        breadth = pd.read_parquet(breadth_path)
        breadth["Date"] = pd.to_datetime(breadth["Date"]).dt.tz_localize(None).astype("datetime64[ns]")
        keep = ["Date", "pct_positive_1d", "pct_positive_5d", "pct_above_sma20", "pct_above_sma50", "pct_above_sma200", "equal_weight_market_return_1d", "equal_weight_market_return_5d"]
        feat = feat.merge(breadth[[c for c in keep if c in breadth.columns]], on="Date", how="left")

    blocked = {"future_return_1d", "future_return_5d", "future_return_10d", "future_return_20d", "target_top_20pct_5d", "target_buy_hold_sell_5d"}
    id_cols = ["Date", "ticker"]
    candidate_feature_cols = [c for c in feat.columns if c not in blocked and c not in id_cols and pd.api.types.is_numeric_dtype(feat[c])]
    feat_out = feat[id_cols + candidate_feature_cols].replace([np.inf, -np.inf], np.nan)
    nan_ratios = {c: float(feat_out[c].isna().mean()) for c in candidate_feature_cols}
    max_nan_ratio = 0.35
    feature_cols = [c for c in candidate_feature_cols if nan_ratios[c] <= max_nan_ratio]
    feature_report = pd.DataFrame({
        "feature": candidate_feature_cols,
        "nan_ratio": [nan_ratios[c] for c in candidate_feature_cols],
        "included_in_feature_columns": [c in feature_cols for c in candidate_feature_cols],
        "excluded_reason": [
            f"nan_ratio>{max_nan_ratio}" if nan_ratios[c] > max_nan_ratio else ""
            for c in candidate_feature_cols
        ],
    })
    atomic_write_parquet(feat_out, TEST_ROOT / "features" / "feature_dataset.parquet")
    (TEST_ROOT / "features" / "feature_columns.json").write_text(json.dumps(feature_cols, indent=2), encoding="utf-8")
    feature_report.to_csv(TEST_ROOT / "reports" / "feature_report.csv", index=False)
    print(f"features rows={len(feat_out)} candidate_feature_cols={len(candidate_feature_cols)} feature_cols={len(feature_cols)} excluded={len(candidate_feature_cols) - len(feature_cols)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
