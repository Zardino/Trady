#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT / "FULL_DATASET"
SERIOUS_ROOT = ROOT / "SERIOUS_MODEL"
PHASE3_ROOT = ROOT / "SERIOUS_RISK_PHASE3"
PHASE4_ROOT = ROOT / "SERIOUS_RISK_PHASE4"

NEW_SCRIPTS = [
    "scripts/risk_07_anti_leakage_audit.py",
    "scripts/risk_08_walkforward_robustness.py",
    "scripts/risk_09_slippage_commissions_stress.py",
    "scripts/risk_10_survivorship_bias_report.py",
    "scripts/risk_11_go_no_go_paper_trading.py",
    "scripts/risk_phase4_run_all.py",
    "scripts/risk_phase4_dashboard.py",
    "scripts/risk_phase4_utils.py",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_phase4_dirs() -> None:
    for name in ["reports", "tables", "charts", "audit", "config", "logs"]:
        (PHASE4_ROOT / name).mkdir(parents=True, exist_ok=True)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=str), encoding="utf-8")


def log_event(message: str, log_name: str = "phase4.log") -> None:
    ensure_phase4_dirs()
    line = f"{now_iso()} {message}"
    with (PHASE4_ROOT / "logs" / log_name).open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def config() -> dict[str, Any]:
    ensure_phase4_dirs()
    path = PHASE4_ROOT / "config" / "validation_config.json"
    if not path.exists():
        src = ROOT / "SERIOUS_RISK_PHASE4" / "config" / "validation_config.json"
        if src.exists():
            path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return load_json(path)


def discover_inputs(cfg: dict[str, Any] | None = None) -> dict[str, Path]:
    cfg = cfg or config()
    phase3 = ROOT / cfg.get("phase3_dir", "SERIOUS_RISK_PHASE3")
    champion = cfg["champion_strategy"]
    candidates = {
        "phase3_summary": [phase3 / "reports" / "regime_strategy_summary.csv"],
        "phase3_new_summary": [phase3 / "reports" / "regime_strategy_summary_new_only.csv"],
        "champion_equity": [phase3 / "backtests" / champion / "equity_curve.csv"],
        "champion_trades": [phase3 / "backtests" / champion / "trades.csv"],
        "champion_positions": [phase3 / "backtests" / champion / "positions.csv"],
        "champion_metrics": [phase3 / "backtests" / champion / "metrics.json"],
        "champion_predictions": [
            SERIOUS_ROOT / "predictions" / "test" / "champion_test_predictions.parquet",
            SERIOUS_ROOT / "predictions" / "test" / f"{champion}_test_predictions.parquet",
        ],
        "test_data": [DATA_ROOT / "ml_ready" / "test.parquet"],
        "feature_columns": [DATA_ROOT / "features" / "feature_columns.json"],
        "market_data": [DATA_ROOT / "processed" / "combined_market_data.parquet"],
        "universe": [DATA_ROOT / "universe" / "sp500_current_constituents.csv"],
        "latest_signals": [SERIOUS_ROOT / "signals" / "latest_signals.csv"],
    }
    found: dict[str, Path] = {}
    for key, paths in candidates.items():
        existing = [p for p in paths if p.exists()]
        if existing:
            found[key] = max(existing, key=lambda p: p.stat().st_mtime)
    missing = [k for k in candidates if k not in found]
    if missing:
        raise FileNotFoundError(f"Missing Phase4 inputs: {missing}")
    write_json({k: str(v) for k, v in found.items()}, PHASE4_ROOT / "audit" / "input_discovery.json")
    return found


def read_inputs(cfg: dict[str, Any] | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    paths = discover_inputs(cfg)
    predictions = pd.read_parquet(paths["champion_predictions"])
    predictions["Date"] = pd.to_datetime(predictions["Date"]).dt.tz_localize(None)
    equity = pd.read_csv(paths["champion_equity"], parse_dates=["Date"])
    trades = pd.read_csv(paths["champion_trades"], parse_dates=["signal_date", "entry_date", "exit_date"])
    positions = pd.read_csv(paths["champion_positions"], parse_dates=["Date", "signal_date"])
    prices = pd.read_parquet(paths["test_data"], columns=[
        "Date", "ticker", "Open", "Close", "future_return_5d", "close_spy",
        "close_spy_return_20d", "vix_close", "pct_above_sma200", "volatility_20d",
    ])
    prices["Date"] = pd.to_datetime(prices["Date"]).dt.tz_localize(None)
    prices = add_universe_metadata(prices)
    predictions = add_universe_metadata(predictions)
    return predictions, equity, trades, positions, prices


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


def build_spy_regime(prices: pd.DataFrame | None = None) -> pd.DataFrame:
    market_path = DATA_ROOT / "processed" / "combined_market_data.parquet"
    if market_path.exists():
        market = pd.read_parquet(market_path)
        market["Date"] = pd.to_datetime(market["Date"]).dt.tz_localize(None)
        spy = market[market["symbol"] == "SPY"][["Date", "Close"]].dropna().drop_duplicates("Date").sort_values("Date")
        spy = spy.rename(columns={"Close": "spy_close"})
    elif prices is not None and "close_spy" in prices:
        spy = prices[["Date", "close_spy"]].drop_duplicates("Date").rename(columns={"close_spy": "spy_close"}).sort_values("Date")
    else:
        raise FileNotFoundError("No SPY data available for regime audit")
    spy["spy_sma100"] = spy["spy_close"].rolling(100, min_periods=100).mean()
    spy["spy_sma200"] = spy["spy_close"].rolling(200, min_periods=200).mean()
    spy["spy_return_1d"] = spy["spy_close"].pct_change()
    spy["spy_vol20_ann"] = spy["spy_return_1d"].rolling(20, min_periods=20).std() * math.sqrt(252)
    if prices is not None:
        dates = prices[["Date"]].drop_duplicates().sort_values("Date")
        return dates.merge(spy, on="Date", how="left")
    return spy


def select_low_turnover(day: pd.DataFrame, previous: set[str], top_n: int, keep_rank: int) -> pd.DataFrame:
    day = day.sort_values(["daily_rank", "ticker"]).copy()
    keep = day[(day["ticker"].isin(previous)) & (day["daily_rank"] <= keep_rank) & (day.get("final_signal", "HOLD") != "SELL")]
    fill = day[~day["ticker"].isin(keep["ticker"])].head(max(0, top_n - len(keep)))
    return pd.concat([keep, fill], ignore_index=True).drop_duplicates("ticker").sort_values(["daily_rank", "ticker"]).head(top_n)


def exposure_ma100_ma200(day: pd.DataFrame, missing_exposure: float = 0.50) -> float:
    if day.empty:
        return missing_exposure
    row = day.iloc[0]
    vals = [row.get("spy_close"), row.get("spy_sma100"), row.get("spy_sma200")]
    if not all(pd.notna(v) and np.isfinite(float(v)) for v in vals):
        return missing_exposure
    close, sma100, sma200 = map(float, vals)
    if close > sma100 and sma100 > sma200:
        return 1.0
    if close > sma200:
        return 0.60
    return 0.30


def pivot_prices(prices: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    open_px = prices.pivot_table(index="Date", columns="ticker", values="Open", aggfunc="first").sort_index()
    close_px = prices.pivot_table(index="Date", columns="ticker", values="Close", aggfunc="first").sort_index()
    close_spy = prices.groupby("Date")["close_spy"].first().sort_index()
    return open_px, close_px, close_spy


def benchmark_period_returns(open_px: pd.DataFrame, close_px: pd.DataFrame, close_spy: pd.Series, entry_date, exit_date) -> tuple[float, float]:
    spy_ret = np.nan
    if entry_date in close_spy.index and exit_date in close_spy.index and close_spy.loc[entry_date] > 0:
        spy_ret = float(close_spy.loc[exit_date] / close_spy.loc[entry_date] - 1.0)
    if entry_date not in open_px.index or exit_date not in open_px.index:
        return spy_ret, np.nan
    entry = open_px.loc[entry_date].where(open_px.loc[entry_date] > 0, close_px.loc[entry_date])
    exit_ = open_px.loc[exit_date].where(open_px.loc[exit_date] > 0, close_px.loc[exit_date])
    ew = (exit_ / entry - 1.0).replace([np.inf, -np.inf], np.nan).dropna()
    return spy_ret, float(ew.mean()) if len(ew) else np.nan


def price_return(open_px: pd.DataFrame, close_px: pd.DataFrame, entry_date, exit_date, ticker: str) -> tuple[float, float, float]:
    try:
        entry_price = float(open_px.at[entry_date, ticker])
    except Exception:
        entry_price = np.nan
    try:
        exit_price = float(open_px.at[exit_date, ticker])
    except Exception:
        exit_price = np.nan
    if not np.isfinite(entry_price) or entry_price <= 0:
        try:
            entry_price = float(close_px.at[entry_date, ticker])
        except Exception:
            entry_price = np.nan
    if not np.isfinite(exit_price) or exit_price <= 0:
        try:
            exit_price = float(close_px.at[exit_date, ticker])
        except Exception:
            exit_price = np.nan
    if not np.isfinite(entry_price) or not np.isfinite(exit_price) or entry_price <= 0:
        return np.nan, entry_price, exit_price
    return float(exit_price / entry_price - 1.0), entry_price, exit_price


def simulate_ranked_strategy(
    signals: pd.DataFrame,
    prices: pd.DataFrame,
    cfg: dict[str, Any],
    cost_per_turnover: float | None = None,
    strategy_name: str = "simulation",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    signals = signals.copy()
    signals["Date"] = pd.to_datetime(signals["Date"]).dt.tz_localize(None)
    prices = prices.copy()
    prices["Date"] = pd.to_datetime(prices["Date"]).dt.tz_localize(None)
    if "spy_sma100" not in signals.columns or "spy_sma200" not in signals.columns:
        regime = build_spy_regime(prices)
        signals = signals.merge(regime, on="Date", how="left")
    open_px, close_px, close_spy = pivot_prices(prices)
    dates = sorted(signals["Date"].dropna().unique())
    rebalance_days = int(cfg.get("rebalance_days", 5))
    rebalance_dates = dates[::rebalance_days]
    initial = float(cfg.get("initial_capital", 10000.0))
    equity = initial
    previous_weights: dict[str, float] = {}
    side_cost = float(cost_per_turnover if cost_per_turnover is not None else cfg.get("cost_per_turnover", 0.0010))
    top_n = int(cfg.get("base_top_n", 20))
    keep_rank = int(cfg.get("keep_rank", 50))
    max_position_weight = float(cfg.get("max_position_weight", 0.10))
    missing_exposure = float(cfg.get("missing_regime_exposure", 0.50))
    equity_rows = [{"Date": rebalance_dates[0], "equity": equity, "period_return": 0.0, "gross_return": 0.0, "cost_return": 0.0, "turnover": 0.0, "exposure": 0.0, "spy_period_return": 0.0, "equal_weight_period_return": 0.0}]
    trades: list[dict[str, Any]] = []
    positions: list[dict[str, Any]] = []
    for i in range(len(rebalance_dates) - 2):
        signal_date = rebalance_dates[i]
        entry_date = rebalance_dates[i + 1]
        exit_date = rebalance_dates[i + 2]
        day = signals[signals["Date"] == signal_date]
        selected = select_low_turnover(day, set(previous_weights), top_n, keep_rank)
        exposure = exposure_ma100_ma200(day, missing_exposure)
        if selected.empty:
            weights: dict[str, float] = {}
        else:
            weight = min(max_position_weight, exposure / len(selected))
            weights = {ticker: weight for ticker in selected["ticker"].tolist()}
            total = sum(weights.values())
            if total > exposure and total > 0:
                weights = {k: v / total * exposure for k, v in weights.items()}
        turnover = sum(abs(weights.get(t, 0.0) - previous_weights.get(t, 0.0)) for t in set(weights) | set(previous_weights))
        cost_return = side_cost * turnover
        gross = 0.0
        for ticker, weight in weights.items():
            ret, entry_price, exit_price = price_return(open_px, close_px, entry_date, exit_date, ticker)
            if not np.isfinite(ret):
                continue
            gross += weight * ret
            row = day[day["ticker"] == ticker].iloc[0] if len(day[day["ticker"] == ticker]) else pd.Series(dtype=object)
            trades.append({
                "strategy": strategy_name,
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
            })
            positions.append({"strategy": strategy_name, "Date": entry_date, "ticker": ticker, "weight": weight, "signal_date": signal_date})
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
            "spy_period_return": spy_ret,
            "equal_weight_period_return": ew_ret,
        })
        previous_weights = weights
    eq = pd.DataFrame(equity_rows)
    tr = pd.DataFrame(trades)
    pos = pd.DataFrame(positions)
    metrics = metrics_from_equity(eq, tr, cfg, strategy_name)
    return eq, tr, pos, metrics


def metrics_from_equity(eq: pd.DataFrame, trades: pd.DataFrame, cfg: dict[str, Any], strategy: str) -> dict[str, Any]:
    if eq.empty:
        return {"strategy": strategy, "critical_nan_count": 99}
    eq = eq.copy()
    eq["Date"] = pd.to_datetime(eq["Date"])
    period = eq["period_return"].iloc[1:].astype(float)
    initial = float(eq["equity"].iloc[0])
    ending = float(eq["equity"].iloc[-1])
    total_return = ending / initial - 1.0
    start, end = eq["Date"].min(), eq["Date"].max()
    years = max((end - start).days / 365.25, 1e-9)
    cagr = (1.0 + total_return) ** (1.0 / years) - 1.0 if total_return > -1 else np.nan
    periods_per_year = 252.0 / int(cfg.get("rebalance_days", 5))
    vol = float(period.std(ddof=0) * math.sqrt(periods_per_year)) if len(period) else np.nan
    downside = period[period < 0]
    downside_vol = float(downside.std(ddof=0) * math.sqrt(periods_per_year)) if len(downside) else np.nan
    sharpe = float(cagr / vol) if vol and np.isfinite(vol) and vol > 0 else np.nan
    sortino = float(cagr / downside_vol) if downside_vol and np.isfinite(downside_vol) and downside_vol > 0 else np.nan
    dd = eq["equity"] / eq["equity"].cummax() - 1.0
    max_dd = float(dd.min())
    calmar = float(cagr / abs(max_dd)) if max_dd < 0 else np.nan
    spy_return = float((1.0 + eq["spy_period_return"].iloc[1:].fillna(0.0)).prod() - 1.0) if "spy_period_return" in eq else np.nan
    ew_return = float((1.0 + eq["equal_weight_period_return"].iloc[1:].fillna(0.0)).prod() - 1.0) if "equal_weight_period_return" in eq else np.nan
    monthly = eq.set_index("Date")["equity"].resample("ME").last().pct_change().dropna()
    return {
        "strategy": strategy,
        "total_return": float(total_return),
        "cagr": float(cagr),
        "annualized_return": float(cagr),
        "annualized_volatility": vol,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_drawdown": max_dd,
        "calmar": calmar,
        "win_rate": float((period > 0).mean()) if len(period) else np.nan,
        "turnover": float(eq["turnover"].iloc[1:].mean()) if "turnover" in eq and len(eq) > 1 else np.nan,
        "turnover_average": float(eq["turnover"].iloc[1:].mean()) if "turnover" in eq and len(eq) > 1 else np.nan,
        "trade_count": int(len(trades)),
        "number_of_trades": int(len(trades)),
        "exposure_average": float(eq["exposure"].iloc[1:].mean()) if "exposure" in eq and len(eq) > 1 else np.nan,
        "worst_month": float(monthly.min()) if len(monthly) else np.nan,
        "best_month": float(monthly.max()) if len(monthly) else np.nan,
        "spy_return": spy_return,
        "equal_weight_universe_return": ew_return,
        "excess_vs_spy": float(total_return - spy_return) if np.isfinite(spy_return) else np.nan,
        "excess_vs_equal_weight": float(total_return - ew_return) if np.isfinite(ew_return) else np.nan,
        "equal_weight_capture_ratio": float(total_return / ew_return) if np.isfinite(ew_return) and ew_return > 0 else np.nan,
        "critical_nan_count": int(sum(pd.isna(x) for x in [total_return, sharpe, max_dd, spy_return, ew_return])),
    }


def subset_equity_metrics(eq: pd.DataFrame, trades: pd.DataFrame, cfg: dict[str, Any], start, end, name: str) -> dict[str, Any]:
    eq = eq.copy()
    eq["Date"] = pd.to_datetime(eq["Date"])
    mask = (eq["Date"] >= pd.Timestamp(start)) & (eq["Date"] <= pd.Timestamp(end))
    sub = eq.loc[mask].copy()
    if len(sub) < 2:
        return {"window": name, "rows": len(sub), "critical_nan_count": 1}
    sub = sub.reset_index(drop=True)
    sub["equity"] = float(sub["equity"].iloc[0]) * (1.0 + sub["period_return"].fillna(0.0)).cumprod()
    tr = trades[(pd.to_datetime(trades["entry_date"]) >= pd.Timestamp(start)) & (pd.to_datetime(trades["entry_date"]) <= pd.Timestamp(end))] if not trades.empty and "entry_date" in trades else pd.DataFrame()
    metrics = metrics_from_equity(sub, tr, cfg, name)
    metrics["window"] = name
    metrics["start"] = str(pd.Timestamp(start).date())
    metrics["end"] = str(pd.Timestamp(end).date())
    metrics["rows"] = int(len(sub))
    return metrics


def save_chart(df: pd.DataFrame, x: str, ycols: list[str], path: Path, title: str) -> bool:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        path.parent.mkdir(parents=True, exist_ok=True)
        fig, ax = plt.subplots(figsize=(11, 5))
        for col in ycols:
            if col in df.columns:
                ax.plot(pd.to_datetime(df[x]), df[col], label=col)
        ax.set_title(title)
        ax.legend()
        ax.grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(path, dpi=140)
        plt.close(fig)
        return True
    except Exception as exc:
        path.with_suffix(".txt").write_text(f"Chart generation failed: {exc}", encoding="utf-8")
        return False


def compile_new_scripts() -> tuple[bool, str]:
    cmd = [sys.executable, "-m", "py_compile"] + [str(ROOT / p) for p in NEW_SCRIPTS]
    proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
    return proc.returncode == 0, (proc.stdout + proc.stderr)


def run_step(script: str) -> tuple[bool, float, str]:
    started = time.time()
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT, text=True, capture_output=True)
    elapsed = time.time() - started
    output = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode == 0, elapsed, output

