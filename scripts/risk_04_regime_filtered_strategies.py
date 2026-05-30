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
RISK3_ROOT = ROOT / "SERIOUS_RISK_PHASE3"

STRATEGIES = [
    "LOW_TURNOVER_TOP20_SPY_MA200_FILTER",
    "LOW_TURNOVER_TOP20_SPY_MA100_MA200_FILTER",
    "LOW_TURNOVER_TOP20_SOFT_VOL_TARGET",
    "LOW_TURNOVER_TOP20_DRAWDOWN_THROTTLE",
    "LOW_TURNOVER_TOP20_REGIME_CASH_GUARD",
    "LOW_TURNOVER_TOP20_COMBINED_RISK",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_dirs() -> None:
    for d in [RISK3_ROOT / "config", RISK3_ROOT / "backtests", RISK3_ROOT / "reports", RISK3_ROOT / "logs"]:
        d.mkdir(parents=True, exist_ok=True)
    for s in STRATEGIES:
        (RISK3_ROOT / "backtests" / s).mkdir(parents=True, exist_ok=True)


def log(message: str) -> None:
    line = f"{now_iso()} {message}"
    path = RISK3_ROOT / "logs" / "risk_04_regime_filtered_strategies.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=str), encoding="utf-8")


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
    if not keep:
        return out
    meta = uni[keep].rename(columns={"ticker_yfinance": "ticker"}).drop_duplicates("ticker")
    return out.merge(meta, on="ticker", how="left")


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    signals_path = SERIOUS_ROOT / "predictions" / "test" / "champion_test_predictions.parquet"
    test_path = DATA_ROOT / "ml_ready" / "test.parquet"
    signals = pd.read_parquet(signals_path)
    signals["Date"] = pd.to_datetime(signals["Date"]).dt.tz_localize(None)
    cols = [
        "Date", "ticker", "Open", "Close", "future_return_5d", "close_spy",
        "close_spy_return_20d", "vix_close", "pct_above_sma200", "volatility_20d",
    ]
    import pyarrow.parquet as pq

    available = set(pq.ParquetFile(test_path).schema.names)
    prices = pd.read_parquet(test_path, columns=[c for c in cols if c in available])
    prices["Date"] = pd.to_datetime(prices["Date"]).dt.tz_localize(None)
    merge_cols = [c for c in prices.columns if c not in signals.columns or c in ("Date", "ticker")]
    signals = signals.merge(prices[merge_cols], on=["Date", "ticker"], how="left")
    signals = add_universe_metadata(signals)
    prices = add_universe_metadata(prices)
    regime = build_spy_regime(prices)
    signals = signals.merge(regime, on="Date", how="left")
    audit = {
        "signals_rows": len(signals),
        "signals_columns": signals.columns.tolist(),
        "prices_rows": len(prices),
        "prices_columns": prices.columns.tolist(),
        "regime_rows": len(regime),
        "regime_columns": regime.columns.tolist(),
        "date_min": str(signals["Date"].min()),
        "date_max": str(signals["Date"].max()),
        "missing_spy_sma200_ratio": float(signals["spy_sma200"].isna().mean()) if "spy_sma200" in signals else 1.0,
    }
    write_json(audit, RISK3_ROOT / "reports" / "phase3_input_audit.json")
    return signals, prices, regime


def build_spy_regime(prices: pd.DataFrame) -> pd.DataFrame:
    market_path = DATA_ROOT / "processed" / "combined_market_data.parquet"
    if market_path.exists():
        market = pd.read_parquet(market_path)
        market["Date"] = pd.to_datetime(market["Date"]).dt.tz_localize(None)
        spy = market[market["symbol"] == "SPY"][["Date", "Close"]].dropna().drop_duplicates("Date").sort_values("Date")
        spy = spy.rename(columns={"Close": "spy_close"})
    else:
        spy = prices[["Date", "close_spy"]].drop_duplicates("Date").rename(columns={"close_spy": "spy_close"}).sort_values("Date")
    if spy.empty:
        dates = prices[["Date"]].drop_duplicates().sort_values("Date")
        for col in ["spy_close", "spy_sma100", "spy_sma200", "spy_return_1d", "spy_vol20_ann"]:
            dates[col] = np.nan
        return dates
    spy["spy_sma100"] = spy["spy_close"].rolling(100, min_periods=100).mean()
    spy["spy_sma200"] = spy["spy_close"].rolling(200, min_periods=200).mean()
    spy["spy_return_1d"] = spy["spy_close"].pct_change()
    spy["spy_vol20_ann"] = spy["spy_return_1d"].rolling(20, min_periods=20).std() * math.sqrt(252)
    test_dates = prices[["Date"]].drop_duplicates().sort_values("Date")
    return test_dates.merge(spy, on="Date", how="left")


def select_low_turnover(day: pd.DataFrame, previous: set[str], top_n: int, keep_rank: int) -> pd.DataFrame:
    day = day.sort_values(["daily_rank", "ticker"]).copy()
    keep = day[(day["ticker"].isin(previous)) & (day["daily_rank"] <= keep_rank) & (day["final_signal"] != "SELL")]
    fill = day[~day["ticker"].isin(keep["ticker"])].head(max(0, top_n - len(keep)))
    selected = pd.concat([keep, fill], ignore_index=True).drop_duplicates("ticker").sort_values(["daily_rank", "ticker"]).head(top_n)
    return selected


def safe_regime(day: pd.DataFrame) -> dict[str, float]:
    row = day.iloc[0] if len(day) else pd.Series(dtype=float)
    return {
        "spy_close": float(row.get("spy_close", np.nan)),
        "spy_sma100": float(row.get("spy_sma100", np.nan)),
        "spy_sma200": float(row.get("spy_sma200", np.nan)),
        "spy_vol20_ann": float(row.get("spy_vol20_ann", np.nan)),
    }


def exposure_ma200(day: pd.DataFrame, cfg: dict[str, Any]) -> float:
    r = safe_regime(day)
    if not np.isfinite(r["spy_close"]) or not np.isfinite(r["spy_sma200"]):
        return float(cfg["missing_regime_exposure"])
    return 1.0 if r["spy_close"] > r["spy_sma200"] else 0.40


def exposure_ma100_ma200(day: pd.DataFrame, cfg: dict[str, Any]) -> float:
    r = safe_regime(day)
    if not all(np.isfinite(r[k]) for k in ["spy_close", "spy_sma100", "spy_sma200"]):
        return float(cfg["missing_regime_exposure"])
    if r["spy_close"] > r["spy_sma100"] and r["spy_sma100"] > r["spy_sma200"]:
        return 1.0
    if r["spy_close"] > r["spy_sma200"]:
        return 0.60
    return 0.30


def exposure_soft_vol(day: pd.DataFrame, cfg: dict[str, Any]) -> float:
    r = safe_regime(day)
    vcfg = cfg["soft_vol_target"]
    if not np.isfinite(r["spy_vol20_ann"]) or r["spy_vol20_ann"] <= 0:
        return float(cfg["missing_regime_exposure"])
    raw = float(vcfg["target_annual_volatility"]) / r["spy_vol20_ann"]
    return float(np.clip(raw, float(vcfg["min_exposure"]), float(vcfg["max_exposure"])))


def update_drawdown_throttle(current: float, drawdown: float, cfg: dict[str, Any]) -> float:
    dcfg = cfg["drawdown_throttle"]
    if drawdown <= float(dcfg["threshold_3"]):
        target = float(dcfg["exposure_3"])
    elif drawdown <= float(dcfg["threshold_2"]):
        target = float(dcfg["exposure_2"])
    elif drawdown <= float(dcfg["threshold_1"]):
        target = float(dcfg["exposure_1"])
    else:
        target = 1.0
    if target < current:
        return target
    return min(target, current + float(dcfg["recovery_step"]))


def exposure_cash_guard(day: pd.DataFrame, cfg: dict[str, Any]) -> float:
    r = safe_regime(day)
    ccfg = cfg["regime_cash_guard"]
    if not np.isfinite(r["spy_close"]) or not np.isfinite(r["spy_sma200"]) or not np.isfinite(r["spy_vol20_ann"]):
        return float(cfg["missing_regime_exposure"])
    below = r["spy_close"] <= r["spy_sma200"]
    high_vol = r["spy_vol20_ann"] > float(ccfg["high_volatility"])
    if below and high_vol:
        return float(ccfg["below_sma200_high_vol_exposure"])
    if below:
        return float(ccfg["below_sma200_normal_vol_exposure"])
    if high_vol:
        return float(ccfg["above_sma200_high_vol_exposure"])
    return float(ccfg["normal_exposure"])


def strategy_exposure(strategy: str, day: pd.DataFrame, drawdown: float, state: dict[str, float], cfg: dict[str, Any]) -> tuple[float, dict[str, float]]:
    if strategy == "LOW_TURNOVER_TOP20_SPY_MA200_FILTER":
        exposure = exposure_ma200(day, cfg)
    elif strategy == "LOW_TURNOVER_TOP20_SPY_MA100_MA200_FILTER":
        exposure = exposure_ma100_ma200(day, cfg)
    elif strategy == "LOW_TURNOVER_TOP20_SOFT_VOL_TARGET":
        exposure = exposure_soft_vol(day, cfg)
    elif strategy == "LOW_TURNOVER_TOP20_DRAWDOWN_THROTTLE":
        state["drawdown_throttle"] = update_drawdown_throttle(state.get("drawdown_throttle", 1.0), drawdown, cfg)
        exposure = state["drawdown_throttle"]
    elif strategy == "LOW_TURNOVER_TOP20_REGIME_CASH_GUARD":
        exposure = exposure_cash_guard(day, cfg)
    elif strategy == "LOW_TURNOVER_TOP20_COMBINED_RISK":
        state["combined_drawdown_throttle"] = update_drawdown_throttle(state.get("combined_drawdown_throttle", 1.0), drawdown, cfg)
        exposure = min(exposure_ma200(day, cfg), exposure_soft_vol(day, cfg), state["combined_drawdown_throttle"])
        exposure = float(np.clip(exposure, float(cfg["combined_risk"]["min_exposure"]), float(cfg["combined_risk"]["max_exposure"])))
    else:
        raise ValueError(strategy)
    exposure = float(np.clip(exposure, 0.0, float(cfg["max_total_exposure"])))
    parts = safe_regime(day)
    parts["strategy_exposure"] = exposure
    return exposure, parts


def build_weights(selected: pd.DataFrame, exposure: float, cfg: dict[str, Any]) -> dict[str, float]:
    if selected.empty or exposure <= 0:
        return {}
    weight = min(float(cfg["max_position_weight"]), exposure / len(selected))
    weights = {ticker: weight for ticker in selected["ticker"].tolist()}
    total = sum(weights.values())
    if total > exposure and total > 0:
        weights = {k: v / total * exposure for k, v in weights.items()}
    return weights


def pivot_prices(prices: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.Series]:
    open_px = prices.pivot_table(index="Date", columns="ticker", values="Open", aggfunc="first").sort_index()
    close_px = prices.pivot_table(index="Date", columns="ticker", values="Close", aggfunc="first").sort_index()
    close_spy = prices.groupby("Date")["close_spy"].first().sort_index()
    all_tickers = sorted(prices["ticker"].dropna().unique())
    return open_px[all_tickers], close_px.reindex(columns=all_tickers), pd.DataFrame(index=open_px.index), close_spy


def price_return(open_px: pd.DataFrame, close_px: pd.DataFrame, entry_date, exit_date, ticker: str) -> tuple[float, float, float]:
    entry_price = open_px.at[entry_date, ticker] if entry_date in open_px.index and ticker in open_px.columns else np.nan
    exit_price = open_px.at[exit_date, ticker] if exit_date in open_px.index and ticker in open_px.columns else np.nan
    if not np.isfinite(entry_price) or entry_price <= 0:
        entry_price = close_px.at[entry_date, ticker] if entry_date in close_px.index and ticker in close_px.columns else np.nan
    if not np.isfinite(exit_price) or exit_price <= 0:
        exit_price = close_px.at[exit_date, ticker] if exit_date in close_px.index and ticker in close_px.columns else np.nan
    if not np.isfinite(entry_price) or not np.isfinite(exit_price) or entry_price <= 0:
        return np.nan, entry_price, exit_price
    return float(exit_price / entry_price - 1.0), float(entry_price), float(exit_price)


def benchmark_period_returns(open_px: pd.DataFrame, close_px: pd.DataFrame, close_spy: pd.Series, entry_date, exit_date) -> tuple[float, float]:
    if entry_date in close_spy.index and exit_date in close_spy.index and close_spy.loc[entry_date] > 0:
        spy_ret = float(close_spy.loc[exit_date] / close_spy.loc[entry_date] - 1.0)
    else:
        spy_ret = np.nan
    if entry_date not in open_px.index or exit_date not in open_px.index:
        return spy_ret, np.nan
    entry = open_px.loc[entry_date].where(open_px.loc[entry_date] > 0, close_px.loc[entry_date])
    exit_ = open_px.loc[exit_date].where(open_px.loc[exit_date] > 0, close_px.loc[exit_date])
    rets = exit_ / entry - 1.0
    return spy_ret, float(rets.replace([np.inf, -np.inf], np.nan).dropna().mean())


def max_drawdown(equity: pd.Series) -> float:
    return float((equity / equity.cummax() - 1.0).min()) if len(equity) else math.nan


def monthly_and_rolling(eq: pd.DataFrame, rebalance_days: int) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if eq.empty:
        return out
    tmp = eq.copy()
    tmp["Date"] = pd.to_datetime(tmp["Date"])
    monthly = tmp.set_index("Date")["equity"].resample("ME").last().pct_change().dropna()
    out["worst_month"] = float(monthly.min()) if len(monthly) else math.nan
    out["best_month"] = float(monthly.max()) if len(monthly) else math.nan
    out["worst_month_label"] = monthly.idxmin().strftime("%Y-%m") if len(monthly) else ""
    out["best_month_label"] = monthly.idxmax().strftime("%Y-%m") if len(monthly) else ""
    periods_30 = max(1, round(30 / rebalance_days))
    periods_90 = max(1, round(90 / rebalance_days))
    period = tmp["period_return"].fillna(0.0)
    roll30 = (1.0 + period).rolling(periods_30).apply(np.prod, raw=True) - 1.0
    roll90 = (1.0 + period).rolling(periods_90).apply(np.prod, raw=True) - 1.0
    out["worst_rolling_30d_return"] = float(roll30.min()) if len(roll30.dropna()) else math.nan
    out["worst_rolling_90d_return"] = float(roll90.min()) if len(roll90.dropna()) else math.nan
    return out


def compute_metrics(strategy: str, equity_rows: list[dict[str, Any]], trades: pd.DataFrame, cfg: dict[str, Any]) -> dict[str, Any]:
    eq = pd.DataFrame(equity_rows)
    period = eq["period_return"].iloc[1:].astype(float) if len(eq) > 1 else pd.Series(dtype=float)
    initial = float(cfg["initial_capital"])
    ending = float(eq["equity"].iloc[-1]) if len(eq) else initial
    total_return = ending / initial - 1.0
    start = pd.to_datetime(eq["Date"]).dropna().min() if len(eq) else pd.NaT
    end = pd.to_datetime(eq["Date"]).dropna().max() if len(eq) else pd.NaT
    years = max((end - start).days / 365.25, 1e-9) if pd.notna(start) and pd.notna(end) else math.nan
    cagr = (1.0 + total_return) ** (1.0 / years) - 1.0 if np.isfinite(years) and total_return > -1 else math.nan
    periods_per_year = 252.0 / int(cfg["rebalance_days"])
    ann_vol = float(period.std(ddof=0) * math.sqrt(periods_per_year)) if len(period) else math.nan
    downside = period[period < 0]
    downside_vol = float(downside.std(ddof=0) * math.sqrt(periods_per_year)) if len(downside) else math.nan
    sharpe = float(cagr / ann_vol) if ann_vol and np.isfinite(ann_vol) and ann_vol > 0 else math.nan
    sortino = float(cagr / downside_vol) if downside_vol and np.isfinite(downside_vol) and downside_vol > 0 else math.nan
    mdd = max_drawdown(eq["equity"]) if len(eq) else math.nan
    calmar = float(cagr / abs(mdd)) if mdd and np.isfinite(mdd) and mdd < 0 else math.nan
    spy_return = float((1.0 + eq["spy_period_return"].iloc[1:].fillna(0.0)).prod() - 1.0) if "spy_period_return" in eq else math.nan
    ew_return = float((1.0 + eq["equal_weight_period_return"].iloc[1:].fillna(0.0)).prod() - 1.0) if "equal_weight_period_return" in eq else math.nan
    extra = monthly_and_rolling(eq, int(cfg["rebalance_days"]))
    critical = ["total_return", "sharpe", "max_drawdown", "turnover_average", "exposure_average"]
    metrics = {
        "strategy": strategy,
        "initial_capital": initial,
        "ending_equity": ending,
        "total_return": float(total_return),
        "cagr": float(cagr),
        "annualized_volatility": ann_vol,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_drawdown": float(mdd),
        "calmar": calmar,
        "win_rate_daily": float((period > 0).mean()) if len(period) else math.nan,
        "average_daily_return": float(period.mean() / int(cfg["rebalance_days"])) if len(period) else math.nan,
        "turnover_average": float(eq["turnover"].iloc[1:].mean()) if len(eq) > 1 else math.nan,
        "number_of_trades": int(len(trades)),
        "exposure_average": float(eq["exposure"].iloc[1:].mean()) if len(eq) > 1 else math.nan,
        "exposure_max": float(eq["exposure"].iloc[1:].max()) if len(eq) > 1 else math.nan,
        "pct_days_reduced_exposure": float((eq["exposure"].iloc[1:] < 0.99).mean()) if len(eq) > 1 else math.nan,
        "spy_return": spy_return,
        "equal_weight_universe_return": ew_return,
        "excess_vs_spy": float(total_return - spy_return) if np.isfinite(spy_return) else math.nan,
        "excess_vs_equal_weight": float(total_return - ew_return) if np.isfinite(ew_return) else math.nan,
        "equal_weight_capture_ratio": float(total_return / ew_return) if np.isfinite(ew_return) and ew_return > 0 else math.nan,
        "commission_pct": float(cfg["commission_pct"]),
        "slippage_pct": float(cfg["slippage_pct"]),
    }
    metrics.update(extra)
    metrics["critical_nan_count"] = int(sum(pd.isna(metrics.get(c)) for c in critical))
    return metrics


def run_strategy(strategy: str, signals: pd.DataFrame, prices: pd.DataFrame, cfg: dict[str, Any]) -> dict[str, Any]:
    out_dir = RISK3_ROOT / "backtests" / strategy
    out_dir.mkdir(parents=True, exist_ok=True)
    dates = sorted(signals["Date"].dropna().unique())
    rebalance_dates = dates[:: int(cfg["rebalance_days"])]
    open_px, close_px, _, close_spy = pivot_prices(prices)
    equity = float(cfg["initial_capital"])
    high_water = equity
    previous_weights: dict[str, float] = {}
    state: dict[str, float] = {"drawdown_throttle": 1.0, "combined_drawdown_throttle": 1.0}
    side_cost = float(cfg["commission_pct"]) + float(cfg["slippage_pct"])
    equity_rows = [{
        "Date": rebalance_dates[0],
        "equity": equity,
        "period_return": 0.0,
        "gross_return": 0.0,
        "cost_return": 0.0,
        "turnover": 0.0,
        "exposure": 0.0,
        "spy_period_return": 0.0,
        "equal_weight_period_return": 0.0,
    }]
    trade_rows = []
    position_rows = []
    for i in range(len(rebalance_dates) - 2):
        signal_date = rebalance_dates[i]
        entry_date = rebalance_dates[i + 1]
        exit_date = rebalance_dates[i + 2]
        high_water = max(high_water, equity)
        drawdown = equity / high_water - 1.0
        day = signals[signals["Date"] == signal_date]
        selected = select_low_turnover(day, set(previous_weights), int(cfg["base_top_n"]), int(cfg["keep_rank"]))
        exposure, regime = strategy_exposure(strategy, day, drawdown, state, cfg)
        weights = build_weights(selected, exposure, cfg)
        turnover = sum(abs(weights.get(t, 0.0) - previous_weights.get(t, 0.0)) for t in set(weights) | set(previous_weights))
        cost_return = side_cost * turnover
        gross = 0.0
        for ticker, weight in weights.items():
            ret, entry_price, exit_price = price_return(open_px, close_px, entry_date, exit_date, ticker)
            if not np.isfinite(ret):
                continue
            gross += weight * ret
            row = day[day["ticker"] == ticker].iloc[0] if len(day[day["ticker"] == ticker]) else pd.Series(dtype=object)
            trade_rows.append({
                "strategy": strategy,
                "signal_date": signal_date,
                "entry_date": entry_date,
                "exit_date": exit_date,
                "ticker": ticker,
                "sector": row.get("sector", ""),
                "daily_rank": row.get("daily_rank", np.nan),
                "weight": weight,
                "entry_price": entry_price,
                "exit_price": exit_price,
                "gross_return": ret,
                "weighted_return": weight * ret,
                "holding_days": int((pd.Timestamp(exit_date) - pd.Timestamp(entry_date)).days),
            })
            position_rows.append({
                "strategy": strategy,
                "Date": entry_date,
                "ticker": ticker,
                "sector": row.get("sector", ""),
                "weight": weight,
                "signal_date": signal_date,
            })
        spy_ret, ew_ret = benchmark_period_returns(open_px, close_px, close_spy, entry_date, exit_date)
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
            "drawdown_before_trade": drawdown,
            "spy_period_return": spy_ret,
            "equal_weight_period_return": ew_ret,
            **regime,
        })
        previous_weights = weights
    eq = pd.DataFrame(equity_rows)
    trades = pd.DataFrame(trade_rows)
    positions = pd.DataFrame(position_rows)
    metrics = compute_metrics(strategy, equity_rows, trades, cfg)
    eq.to_csv(out_dir / "equity_curve.csv", index=False)
    trades.to_csv(out_dir / "trades.csv", index=False)
    positions.to_csv(out_dir / "positions.csv", index=False)
    write_json(metrics, out_dir / "metrics.json")
    report = ["# Phase 3 Regime Backtest", "", f"Strategy: {strategy}", "", "```json", json.dumps(metrics, indent=2), "```"]
    (out_dir / "report.md").write_text("\n".join(report), encoding="utf-8")
    return metrics


def main() -> int:
    ensure_dirs()
    log("START phase3 regime filtered strategies")
    cfg_path = RISK3_ROOT / "config" / "regime_risk_config.json"
    cfg = load_json(cfg_path)
    signals, prices, _ = load_inputs()
    metrics = []
    for idx, strategy in enumerate(STRATEGIES, start=1):
        log(f"[{idx}/{len(STRATEGIES)}] RUN {strategy}")
        metrics.append(run_strategy(strategy, signals, prices, cfg))
    summary = pd.DataFrame(metrics).sort_values(["sharpe", "total_return"], ascending=False)
    summary.to_csv(RISK3_ROOT / "reports" / "regime_strategy_summary_new_only.csv", index=False)
    log("DONE phase3 regime filtered strategies")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

