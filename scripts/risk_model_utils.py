#!/usr/bin/env python3
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT / "FULL_DATASET"
SERIOUS_ROOT = ROOT / "SERIOUS_MODEL"
RISK_ROOT = ROOT / "SERIOUS_RISK_MANAGED"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_risk_dirs() -> None:
    for d in [RISK_ROOT / "config", RISK_ROOT / "backtests", RISK_ROOT / "reports", RISK_ROOT / "logs"]:
        d.mkdir(parents=True, exist_ok=True)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=str), encoding="utf-8")


def log_event(message: str, log_path: Path) -> None:
    line = f"{utc_now_iso()} {message}"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def max_drawdown(equity: pd.Series) -> float:
    peak = equity.cummax()
    dd = equity / peak - 1.0
    return float(dd.min()) if len(dd) else math.nan


def drawdown_series(equity: pd.Series) -> pd.Series:
    return equity / equity.cummax() - 1.0


def add_universe_metadata(df: pd.DataFrame) -> pd.DataFrame:
    path = DATA_ROOT / "universe" / "sp500_current_constituents.csv"
    if not path.exists() or "ticker" not in df.columns:
        return df
    out = df.copy()
    for col in ["company_name", "sector"]:
        if col in out.columns:
            out = out.drop(columns=[col])
    uni = pd.read_csv(path)
    keep = [c for c in ["ticker_yfinance", "company_name", "sector"] if c in uni.columns]
    meta = uni[keep].rename(columns={"ticker_yfinance": "ticker"}).drop_duplicates("ticker")
    return out.merge(meta, on="ticker", how="left")


def load_test_signals_and_prices() -> tuple[pd.DataFrame, pd.DataFrame]:
    signals = pd.read_parquet(SERIOUS_ROOT / "predictions" / "test" / "champion_test_predictions.parquet")
    signals["Date"] = pd.to_datetime(signals["Date"]).dt.tz_localize(None)
    cols = [
        "Date", "ticker", "Open", "Close", "future_return_5d", "close_spy",
        "close_spy_return_20d", "vix_close", "pct_above_sma200", "volatility_20d",
        "return_20d", "return_20d_vs_spy",
    ]
    import pyarrow.parquet as pq

    available = set(pq.ParquetFile(DATA_ROOT / "ml_ready" / "test.parquet").schema.names)
    prices = pd.read_parquet(DATA_ROOT / "ml_ready" / "test.parquet", columns=[c for c in cols if c in available])
    prices["Date"] = pd.to_datetime(prices["Date"]).dt.tz_localize(None)
    merge_cols = [c for c in prices.columns if c not in signals.columns or c in ("Date", "ticker")]
    signals = signals.merge(prices[merge_cols], on=["Date", "ticker"], how="left")
    signals = add_universe_metadata(signals)
    prices = add_universe_metadata(prices)
    return signals, prices


def consecutive_loss_streak(returns: pd.Series) -> int:
    max_streak = 0
    streak = 0
    for val in returns.fillna(0.0):
        if val < 0:
            streak += 1
            max_streak = max(max_streak, streak)
        else:
            streak = 0
    return int(max_streak)


def monthly_stats(equity_curve: pd.DataFrame) -> tuple[float, float, str, str]:
    eq = equity_curve.copy()
    if eq.empty or "Date" not in eq:
        return math.nan, math.nan, "", ""
    eq["Date"] = pd.to_datetime(eq["Date"])
    monthly = eq.set_index("Date")["equity"].resample("ME").last().pct_change().dropna()
    if monthly.empty:
        return math.nan, math.nan, "", ""
    worst_idx = monthly.idxmin()
    best_idx = monthly.idxmax()
    return float(monthly.min()), float(monthly.max()), worst_idx.strftime("%Y-%m"), best_idx.strftime("%Y-%m")


def compute_metrics(strategy: str, equity_rows: list[dict[str, Any]], trades: pd.DataFrame, positions: pd.DataFrame, config: dict[str, Any], spy: pd.Series, ew_daily: pd.Series) -> dict[str, Any]:
    eq = pd.DataFrame(equity_rows)
    period = eq["period_return"].iloc[1:].astype(float) if len(eq) > 1 else pd.Series(dtype=float)
    initial = float(config["initial_capital"])
    ending = float(eq["equity"].iloc[-1]) if len(eq) else initial
    total_return = ending / initial - 1.0
    periods_per_year = 252.0 / int(config["rebalance_days"])
    ann_return = (1.0 + total_return) ** (periods_per_year / max(len(period), 1)) - 1.0 if len(period) else math.nan
    vol = float(period.std(ddof=0) * math.sqrt(periods_per_year)) if len(period) else math.nan
    downside = period[period < 0]
    downside_vol = float(downside.std(ddof=0) * math.sqrt(periods_per_year)) if len(downside) else math.nan
    sharpe = float(ann_return / vol) if vol and np.isfinite(vol) and vol > 0 else math.nan
    sortino = float(ann_return / downside_vol) if downside_vol and np.isfinite(downside_vol) and downside_vol > 0 else math.nan
    mdd = max_drawdown(eq["equity"]) if len(eq) else math.nan
    calmar = float(ann_return / abs(mdd)) if mdd and np.isfinite(mdd) and mdd < 0 else math.nan
    wins = trades[trades["gross_return"] > 0] if not trades.empty else pd.DataFrame()
    losses = trades[trades["gross_return"] < 0] if not trades.empty else pd.DataFrame()
    profit_factor = float(wins["gross_return"].sum() / abs(losses["gross_return"].sum())) if len(losses) and abs(losses["gross_return"].sum()) > 0 else math.nan
    worst_month, best_month, worst_month_label, best_month_label = monthly_stats(eq)
    start = pd.to_datetime(eq["Date"]).dropna().min() if len(eq) else pd.NaT
    end = pd.to_datetime(eq["Date"]).dropna().max() if len(eq) else pd.NaT
    spy_return = math.nan
    ew_return = math.nan
    if pd.notna(start) and pd.notna(end) and start in spy.index and end in spy.index:
        spy_return = float(spy.loc[end] / spy.loc[start] - 1.0)
    ew = ew_daily.loc[(ew_daily.index >= start) & (ew_daily.index <= end)] if pd.notna(start) else pd.Series(dtype=float)
    if len(ew):
        ew_return = float((1.0 + ew.fillna(0.0)).prod() - 1.0)
    return {
        "strategy": strategy,
        "initial_capital": initial,
        "ending_equity": ending,
        "total_return": float(total_return),
        "annualized_return": float(ann_return),
        "volatility": vol,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_drawdown": float(mdd),
        "calmar": calmar,
        "win_rate_trade": float((trades["gross_return"] > 0).mean()) if len(trades) else math.nan,
        "profit_factor": profit_factor,
        "number_of_trades": int(len(trades)),
        "average_holding_days": float(trades["holding_days"].mean()) if len(trades) else math.nan,
        "turnover_average": float(eq["turnover"].iloc[1:].mean()) if "turnover" in eq and len(eq) > 1 else math.nan,
        "exposure_average": float(eq["exposure"].iloc[1:].mean()) if "exposure" in eq and len(eq) > 1 else math.nan,
        "exposure_max": float(eq["exposure"].iloc[1:].max()) if "exposure" in eq and len(eq) > 1 else math.nan,
        "worst_month": worst_month,
        "best_month": best_month,
        "worst_month_label": worst_month_label,
        "best_month_label": best_month_label,
        "consecutive_losing_periods": consecutive_loss_streak(period),
        "spy_buy_hold_return": spy_return,
        "equal_weight_universe_return": ew_return,
        "excess_vs_spy": float(total_return - spy_return) if np.isfinite(spy_return) else math.nan,
        "excess_vs_equal_weight": float(total_return - ew_return) if np.isfinite(ew_return) else math.nan,
        "commission_pct": float(config["commission_pct"]),
        "slippage_pct": float(config["slippage_pct"]),
    }

