#!/usr/bin/env python3
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from risk_model_utils import RISK_ROOT, compute_metrics, ensure_risk_dirs, load_json, load_test_signals_and_prices, log_event, write_json


STRATEGIES = [
    "TOP5_CASH_GUARD",
    "TOP10_SECTOR_CAP",
    "TOP20_VOL_TARGET",
    "TOP20_DRAWDOWN_GUARD",
    "CONFIDENCE_STRICT",
    "HYBRID_TOP10_RISK_FILTERED",
    "LOW_TURNOVER_TOP20",
]


def market_is_risky(day: pd.DataFrame, cfg: dict) -> bool:
    filt = cfg["market_regime_filter"]
    if not filt.get("enabled", True):
        return False
    vix = day["vix_close"].max(skipna=True) if "vix_close" in day else np.nan
    breadth = day["pct_above_sma200"].mean(skipna=True) if "pct_above_sma200" in day else np.nan
    spy_trend = day["close_spy_return_20d"].mean(skipna=True) if "close_spy_return_20d" in day else np.nan
    risky = False
    if pd.notna(vix) and vix >= float(filt["vix_threshold"]):
        risky = True
    if pd.notna(breadth) and breadth < float(filt["breadth_min_pct_above_sma200"]):
        risky = True
    if filt.get("spy_trend_required", True) and pd.notna(spy_trend) and spy_trend < 0:
        risky = True
    return bool(risky)


def apply_sector_cap(candidates: pd.DataFrame, top_n: int, max_sector_weight: float, max_position_weight: float) -> pd.DataFrame:
    selected = []
    sector_counts: dict[str, int] = {}
    max_per_sector = max(1, int(math.floor(max_sector_weight / max_position_weight)))
    for _, row in candidates.sort_values("daily_rank").iterrows():
        sector = str(row.get("sector", "Unknown"))
        if sector_counts.get(sector, 0) >= max_per_sector:
            continue
        selected.append(row)
        sector_counts[sector] = sector_counts.get(sector, 0) + 1
        if len(selected) >= top_n:
            break
    return pd.DataFrame(selected)


def inverse_vol_weights(sel: pd.DataFrame, exposure: float, cfg: dict) -> dict[str, float]:
    if sel.empty or exposure <= 0:
        return {}
    min_w = float(cfg["volatility_sizing"]["min_position_weight"])
    max_w = float(cfg["max_position_weight"])
    vols = pd.to_numeric(sel.get("volatility_20d", pd.Series(index=sel.index, data=np.nan)), errors="coerce")
    inv = 1.0 / vols.replace(0, np.nan)
    inv = inv.replace([np.inf, -np.inf], np.nan).fillna(inv.median()).fillna(1.0)
    raw = inv / inv.sum()
    weights = (raw * exposure).clip(lower=min_w, upper=max_w)
    if weights.sum() > exposure:
        weights = weights / weights.sum() * exposure
    return dict(zip(sel["ticker"], weights))


def equal_weights(sel: pd.DataFrame, exposure: float, cfg: dict) -> dict[str, float]:
    if sel.empty or exposure <= 0:
        return {}
    w = min(float(cfg["max_position_weight"]), exposure / len(sel))
    weights = {ticker: w for ticker in sel["ticker"].tolist()}
    total = sum(weights.values())
    if total > exposure:
        weights = {k: v / total * exposure for k, v in weights.items()}
    return weights


def choose_weights(strategy: str, day: pd.DataFrame, previous_weights: dict[str, float], drawdown: float, stopped: bool, cfg: dict) -> tuple[dict[str, float], dict]:
    day = day.sort_values("daily_rank").copy()
    risky = market_is_risky(day, cfg)
    max_pos_w = float(cfg["max_position_weight"])
    max_sector = float(cfg["max_sector_weight"])
    max_exposure = float(cfg["max_total_exposure"])
    exposure = max_exposure
    note = {"market_risky": risky, "drawdown": drawdown, "stopped": stopped}

    if strategy == "TOP5_CASH_GUARD":
        sel = day[day["daily_rank"] <= 5]
        exposure = 0.50 if risky else min(max_exposure, len(sel) * max_pos_w)
        return equal_weights(sel, exposure, cfg), note

    if strategy == "TOP10_SECTOR_CAP":
        sel = apply_sector_cap(day, 10, max_sector, max_pos_w)
        return equal_weights(sel, min(max_exposure, len(sel) * max_pos_w), cfg), note

    if strategy == "TOP20_VOL_TARGET":
        sel = day[day["daily_rank"] <= 20]
        avg_vol = pd.to_numeric(sel.get("volatility_20d"), errors="coerce").mean()
        ann_vol = avg_vol * math.sqrt(252) if pd.notna(avg_vol) else 0.20
        exposure = min(max_exposure, float(cfg["volatility_sizing"]["target_volatility"]) / max(ann_vol, 0.05))
        if risky:
            exposure *= 0.60
        return inverse_vol_weights(sel, exposure, cfg), note

    if strategy == "TOP20_DRAWDOWN_GUARD":
        guard = cfg["drawdown_guard"]
        if stopped:
            return {}, note
        exposure = 0.50 if drawdown <= float(guard["reduce_exposure_at_drawdown"]) else max_exposure
        sel = day[day["daily_rank"] <= 20]
        return equal_weights(sel, min(exposure, len(sel) * max_pos_w), cfg), note

    if strategy == "CONFIDENCE_STRICT":
        threshold = 0.78 if risky else 0.70
        sel = day[(day["final_signal"] == "BUY") & (day["confidence"] >= threshold)].head(15)
        return equal_weights(sel, min(max_exposure, len(sel) * max_pos_w), cfg), note

    if strategy == "HYBRID_TOP10_RISK_FILTERED":
        guard = cfg["drawdown_guard"]
        if stopped:
            return {}, note
        if risky:
            exposure = 0.40
        if drawdown <= float(guard["reduce_exposure_at_drawdown"]):
            exposure = min(exposure, 0.50)
        sel = apply_sector_cap(day, 10, max_sector, max_pos_w)
        return equal_weights(sel, min(exposure, len(sel) * max_pos_w), cfg), note

    if strategy == "LOW_TURNOVER_TOP20":
        keep = day[(day["ticker"].isin(previous_weights)) & (day["daily_rank"] <= 50) & (day["final_signal"] != "SELL")]
        new = day[~day["ticker"].isin(keep["ticker"])].head(max(0, 20 - len(keep)))
        sel = pd.concat([keep, new], ignore_index=True).sort_values("daily_rank").head(20)
        exposure = 0.70 if risky else max_exposure
        return equal_weights(sel, min(exposure, len(sel) * max_pos_w), cfg), note

    raise ValueError(strategy)


def run_strategy(strategy: str, signals: pd.DataFrame, prices: pd.DataFrame, cfg: dict) -> dict:
    out_dir = RISK_ROOT / "backtests" / strategy
    out_dir.mkdir(parents=True, exist_ok=True)
    dates = sorted(signals["Date"].dropna().unique())
    rebalance_dates = dates[:: int(cfg["rebalance_days"])]
    price_idx = prices.set_index(["Date", "ticker"])
    spy = prices.groupby("Date")["close_spy"].first().dropna()
    ew_daily = prices.groupby("Date")["future_return_5d"].mean()
    equity = float(cfg["initial_capital"])
    high_water = equity
    stopped = False
    previous_weights: dict[str, float] = {}
    side_cost = float(cfg["commission_pct"]) + float(cfg["slippage_pct"])
    equity_rows = [{"Date": rebalance_dates[0], "equity": equity, "period_return": 0.0, "gross_return": 0.0, "cost_return": 0.0, "turnover": 0.0, "exposure": 0.0}]
    trade_rows = []
    position_rows = []

    for i in range(len(rebalance_dates) - 2):
        signal_date = rebalance_dates[i]
        entry_date = rebalance_dates[i + 1]
        exit_date = rebalance_dates[i + 2]
        high_water = max(high_water, equity)
        dd = equity / high_water - 1.0
        guard = cfg["drawdown_guard"]
        if guard.get("enabled", True) and dd <= float(guard["stop_new_positions_at_drawdown"]):
            stopped = True
        if stopped and dd >= float(guard["recovery_threshold"]):
            stopped = False
        day = signals[signals["Date"] == signal_date]
        weights, note = choose_weights(strategy, day, previous_weights, dd, stopped, cfg)
        turnover = sum(abs(weights.get(t, 0.0) - previous_weights.get(t, 0.0)) for t in set(weights) | set(previous_weights))
        cost_return = side_cost * turnover
        gross = 0.0
        for ticker, weight in weights.items():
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
            gross += weight * ret
            sector = day.loc[day["ticker"] == ticker, "sector"].iloc[0] if "sector" in day and len(day.loc[day["ticker"] == ticker]) else ""
            trade_rows.append({
                "strategy": strategy,
                "signal_date": signal_date,
                "entry_date": entry_date,
                "exit_date": exit_date,
                "ticker": ticker,
                "sector": sector,
                "weight": weight,
                "entry_price": entry_price,
                "exit_price": exit_price,
                "gross_return": ret,
                "weighted_return": weight * ret,
                "holding_days": int((pd.Timestamp(exit_date) - pd.Timestamp(entry_date)).days),
                **note,
            })
            position_rows.append({"strategy": strategy, "Date": entry_date, "ticker": ticker, "sector": sector, "weight": weight, "signal_date": signal_date})
        net = gross - cost_return
        equity *= max(0.0, 1.0 + net)
        equity_rows.append({
            "Date": exit_date,
            "equity": equity,
            "period_return": net,
            "gross_return": gross,
            "cost_return": cost_return,
            "turnover": turnover,
            "exposure": sum(weights.values()),
            "drawdown_before_trade": dd,
            "market_risky": note["market_risky"],
            "stopped": stopped,
        })
        previous_weights = weights

    eq = pd.DataFrame(equity_rows)
    trades = pd.DataFrame(trade_rows)
    positions = pd.DataFrame(position_rows)
    metrics = compute_metrics(strategy, equity_rows, trades, positions, cfg, spy, ew_daily)
    eq.to_csv(out_dir / "equity_curve.csv", index=False)
    trades.to_csv(out_dir / "trades.csv", index=False)
    positions.to_csv(out_dir / "positions.csv", index=False)
    write_json(metrics, out_dir / "metrics.json")
    report = ["# Risk Managed Backtest", "", f"Strategy: {strategy}", "", "```json", json.dumps(metrics, indent=2), "```"]
    (out_dir / "report.md").write_text("\n".join(report), encoding="utf-8")
    return metrics


def main() -> int:
    ensure_risk_dirs()
    log_path = RISK_ROOT / "logs" / "risk_01_backtest_risk_managed_strategies.log"
    log_event("START risk-managed backtests", log_path)
    cfg = load_json(RISK_ROOT / "config" / "risk_strategy_config.json")
    signals, prices = load_test_signals_and_prices()
    metrics = []
    for strategy in STRATEGIES:
        log_event(f"RUN {strategy}", log_path)
        metrics.append(run_strategy(strategy, signals, prices, cfg))
    pd.DataFrame(metrics).to_csv(RISK_ROOT / "reports" / "risk_strategy_summary_new_only.csv", index=False)
    log_event("DONE risk-managed backtests", log_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

