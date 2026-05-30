#!/usr/bin/env python3
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from serious_model_utils import DATA_ROOT, SERIOUS_ROOT, ensure_serious_dirs, log_event, read_schema_columns, write_json


def max_drawdown(equity: pd.Series) -> float:
    peak = equity.cummax()
    dd = equity / peak - 1.0
    return float(dd.min()) if len(dd) else math.nan


def strategy_selection(signals: pd.DataFrame, strategy: str, cfg: dict) -> pd.DataFrame:
    if strategy in {"strategy_top5", "strategy_top10", "strategy_top20"}:
        return signals[signals["daily_rank"] <= int(cfg["top_n"])].copy()
    if strategy == "strategy_confidence":
        out = signals[(signals["final_signal"] == "BUY") & (signals["confidence"] >= float(cfg["min_confidence"]))].copy()
        return out.sort_values(["Date", "daily_rank"]).groupby("Date").head(int(cfg["top_n"]))
    if strategy == "strategy_risk_filtered":
        pieces = []
        for date, g in signals.groupby("Date", sort=True):
            risk = bool((g["vix_close"].max(skipna=True) >= float(cfg["vix_high"])) or (g["pct_above_sma200"].mean(skipna=True) < float(cfg["pct_above_sma200_min"])))
            top_n = int(cfg["risk_top_n"] if risk else cfg["top_n"])
            chosen = g[g["daily_rank"] <= top_n].copy()
            chosen["risk_reduced"] = risk
            pieces.append(chosen)
        return pd.concat(pieces, ignore_index=True) if pieces else signals.head(0).copy()
    raise ValueError(f"unknown strategy {strategy}")


def run_strategy(strategy: str, strategy_cfg: dict, signals: pd.DataFrame, prices: pd.DataFrame, config: dict) -> dict:
    initial = float(config["initial_capital"])
    side_cost = float(config["commission_rate"]) + float(config["slippage_rate"])
    rebalance_days = int(config["rebalance_days"])
    selected = strategy_selection(signals, strategy, strategy_cfg)
    dates = sorted(signals["Date"].dropna().unique())
    rebalance_signal_dates = dates[::rebalance_days]
    price_idx = prices.set_index(["Date", "ticker"])
    spy = prices.groupby("Date")["close_spy"].first().dropna()
    universe_daily = prices.groupby("Date")["future_return_5d"].mean()
    equity = initial
    previous: set[str] = set()
    equity_rows = [{"Date": rebalance_signal_dates[0] if rebalance_signal_dates else None, "equity": equity, "period_return": 0.0, "gross_return": 0.0, "cost_return": 0.0}]
    trade_rows = []
    position_rows = []
    period_returns = []
    turnovers = []
    exposures = []

    for i in range(len(rebalance_signal_dates) - 2):
        signal_date = rebalance_signal_dates[i]
        entry_date = rebalance_signal_dates[i + 1]
        exit_date = rebalance_signal_dates[i + 2]
        day_sel = selected[selected["Date"] == signal_date].sort_values("daily_rank")
        tickers = day_sel["ticker"].drop_duplicates().tolist()
        if not tickers:
            tickers = []
        current = set(tickers)
        buys = len(current - previous)
        sells = len(previous - current)
        turnover = (buys + sells) / max(len(current) if current else len(previous), 1)
        if not previous and current:
            turnover = 1.0
        cost_return = side_cost * turnover
        returns = []
        for ticker in tickers:
            try:
                entry = price_idx.loc[(entry_date, ticker)]
                exit_ = price_idx.loc[(exit_date, ticker)]
            except KeyError:
                continue
            entry_price = float(entry.get("Open", np.nan))
            exit_price = float(exit_.get("Open", np.nan))
            if not np.isfinite(entry_price) or entry_price <= 0:
                entry_price = float(entry.get("Close", np.nan))
            if not np.isfinite(exit_price) or exit_price <= 0:
                exit_price = float(exit_.get("Close", np.nan))
            if not np.isfinite(entry_price) or not np.isfinite(exit_price) or entry_price <= 0:
                continue
            ret = exit_price / entry_price - 1.0
            returns.append(ret)
            trade_rows.append({
                "strategy": strategy,
                "signal_date": signal_date,
                "entry_date": entry_date,
                "exit_date": exit_date,
                "ticker": ticker,
                "entry_price": entry_price,
                "exit_price": exit_price,
                "gross_return": ret,
                "net_return_after_allocated_cost": ret - cost_return / max(len(tickers), 1),
                "holding_days": int((pd.Timestamp(exit_date) - pd.Timestamp(entry_date)).days),
            })
            position_rows.append({"strategy": strategy, "Date": entry_date, "ticker": ticker, "weight": 1.0 / max(len(tickers), 1), "signal_date": signal_date})
        gross = float(np.mean(returns)) if returns else 0.0
        net = gross - cost_return
        equity *= max(0.0, 1.0 + net)
        period_returns.append(net)
        turnovers.append(turnover)
        exposures.append(min(1.0, len(tickers) * float(config.get("max_position_weight", 0.20))))
        equity_rows.append({"Date": exit_date, "equity": equity, "period_return": net, "gross_return": gross, "cost_return": cost_return})
        previous = current

    eq = pd.DataFrame(equity_rows)
    trades = pd.DataFrame(trade_rows)
    positions = pd.DataFrame(position_rows)
    period = pd.Series(period_returns, dtype=float)
    total_return = equity / initial - 1.0
    periods_per_year = 252.0 / rebalance_days
    ann_return = (1.0 + total_return) ** (periods_per_year / max(len(period), 1)) - 1.0 if len(period) else math.nan
    vol = float(period.std(ddof=0) * math.sqrt(periods_per_year)) if len(period) else math.nan
    sharpe = float(ann_return / vol) if vol and np.isfinite(vol) and vol > 0 else math.nan
    wins = trades[trades["gross_return"] > 0]
    losses = trades[trades["gross_return"] < 0]
    profit_factor = float(wins["gross_return"].sum() / abs(losses["gross_return"].sum())) if len(losses) and abs(losses["gross_return"].sum()) > 0 else math.nan
    start = eq["Date"].dropna().min()
    end = eq["Date"].dropna().max()
    spy_return = math.nan
    ew_return = math.nan
    if pd.notna(start) and pd.notna(end) and start in spy.index and end in spy.index:
        spy_return = float(spy.loc[end] / spy.loc[start] - 1.0)
    ew = universe_daily.loc[(universe_daily.index >= start) & (universe_daily.index <= end)] if pd.notna(start) else pd.Series(dtype=float)
    if len(ew):
        ew_return = float((1.0 + ew.fillna(0.0)).prod() - 1.0)
    metrics = {
        "strategy": strategy,
        "initial_capital": initial,
        "ending_equity": float(equity),
        "total_return": float(total_return),
        "annualized_return": float(ann_return),
        "volatility": vol,
        "sharpe": sharpe,
        "max_drawdown": max_drawdown(eq["equity"]) if len(eq) else math.nan,
        "win_rate_trade": float((trades["gross_return"] > 0).mean()) if len(trades) else math.nan,
        "profit_factor": profit_factor,
        "number_of_trades": int(len(trades)),
        "average_holding_days": float(trades["holding_days"].mean()) if len(trades) else math.nan,
        "best_trade": float(trades["gross_return"].max()) if len(trades) else math.nan,
        "worst_trade": float(trades["gross_return"].min()) if len(trades) else math.nan,
        "exposure_average": float(np.mean(exposures)) if exposures else 0.0,
        "turnover_average": float(np.mean(turnovers)) if turnovers else 0.0,
        "spy_buy_hold_return": spy_return,
        "equal_weight_universe_return": ew_return,
        "commission_rate": float(config["commission_rate"]),
        "slippage_rate": float(config["slippage_rate"]),
        "fx_assumption": config["fx_assumption"],
    }
    out_dir = SERIOUS_ROOT / "backtests" / strategy
    eq.to_csv(out_dir / "equity_curve.csv", index=False)
    trades.to_csv(out_dir / "trades.csv", index=False)
    positions.to_csv(out_dir / "positions.csv", index=False)
    write_json(metrics, out_dir / "metrics.json")
    report = ["# Backtest Report", "", f"Strategy: {strategy}", "", "```json", json.dumps(metrics, indent=2), "```"]
    (out_dir / "report.md").write_text("\n".join(report), encoding="utf-8")
    return metrics


def main() -> int:
    ensure_serious_dirs()
    log_path = SERIOUS_ROOT / "logs" / "serious_04_backtest_engine.log"
    log_event("START backtest engine", log_path)
    config = json.loads((SERIOUS_ROOT / "config" / "backtest_config.json").read_text())
    signals = pd.read_parquet(SERIOUS_ROOT / "predictions" / "test" / "champion_test_predictions.parquet")
    signals["Date"] = pd.to_datetime(signals["Date"]).dt.tz_localize(None)
    needed = ["Date", "ticker", "Open", "Close", "future_return_5d", "close_spy", "vix_close", "pct_above_sma200"]
    available = set(read_schema_columns(DATA_ROOT / "ml_ready" / "test.parquet"))
    prices = pd.read_parquet(DATA_ROOT / "ml_ready" / "test.parquet", columns=[c for c in needed if c in available])
    prices["Date"] = pd.to_datetime(prices["Date"]).dt.tz_localize(None)
    merge_cols = [c for c in ["Date", "ticker", "Open", "vix_close", "pct_above_sma200", "close_spy"] if c in prices.columns and c not in signals.columns]
    if merge_cols:
        signals = signals.merge(prices[["Date", "ticker"] + [c for c in merge_cols if c not in ("Date", "ticker")]], on=["Date", "ticker"], how="left")
    metrics = []
    for strategy, cfg in config["strategies"].items():
        log_event(f"RUN backtest {strategy}", log_path)
        metrics.append(run_strategy(strategy, cfg, signals, prices, config))
    pd.DataFrame(metrics).to_csv(SERIOUS_ROOT / "reports" / "backtest_summary.csv", index=False)
    log_event("DONE backtest engine", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

