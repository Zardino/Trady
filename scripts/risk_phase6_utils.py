#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from risk_phase4_utils import ROOT, DATA_ROOT, SERIOUS_ROOT, build_spy_regime

PHASE6_ROOT = ROOT / "SERIOUS_RISK_PHASE6"
PHASE3_ROOT = ROOT / "SERIOUS_RISK_PHASE3"
PHASE4_ROOT = ROOT / "SERIOUS_RISK_PHASE4"

NEW_PHASE6_SCRIPTS = [
    "scripts/risk_phase6_utils.py",
    "scripts/risk_25_universe_source_audit.py",
    "scripts/risk_26_build_point_in_time_universe.py",
    "scripts/risk_27_survivorship_bias_impact_test.py",
    "scripts/risk_28_point_in_time_go_no_go.py",
    "scripts/risk_phase6_run_all.py",
    "scripts/risk_phase6_dashboard.py",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_dirs() -> None:
    for name in ["config", "tables", "audit", "reports", "charts", "logs"]:
        (PHASE6_ROOT / name).mkdir(parents=True, exist_ok=True)


def log(message: str, name: str = "phase6.log") -> None:
    ensure_dirs()
    line = f"{now_iso()} {message}"
    with (PHASE6_ROOT / "logs" / name).open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=str), encoding="utf-8")


def write_md(lines: list[str], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def config() -> dict[str, Any]:
    ensure_dirs()
    return load_json(PHASE6_ROOT / "config" / "phase6_config.json")


def normalize_ticker(ticker: Any) -> str:
    return str(ticker).strip().upper().replace(".", "-")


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
    meta["ticker"] = meta["ticker"].map(normalize_ticker)
    out["ticker"] = out["ticker"].map(normalize_ticker)
    return out.merge(meta, on="ticker", how="left")


@dataclass
class Context:
    signals: pd.DataFrame
    prices: pd.DataFrame
    open_px: pd.DataFrame
    close_px: pd.DataFrame
    close_spy: pd.Series
    dates: list
    cfg: dict[str, Any]


def load_context(cfg: dict[str, Any] | None = None) -> Context:
    cfg = cfg or config()
    signals = pd.read_parquet(SERIOUS_ROOT / "predictions" / "test" / "champion_test_predictions.parquet")
    signals["Date"] = pd.to_datetime(signals["Date"]).dt.tz_localize(None)
    signals["ticker"] = signals["ticker"].map(normalize_ticker)
    cols = [
        "Date", "ticker", "Open", "Close", "future_return_5d", "close_spy",
        "close_spy_return_20d", "vix_close", "pct_above_sma200", "volatility_20d",
    ]
    prices = pd.read_parquet(DATA_ROOT / "ml_ready" / "test.parquet", columns=cols)
    prices["Date"] = pd.to_datetime(prices["Date"]).dt.tz_localize(None)
    prices["ticker"] = prices["ticker"].map(normalize_ticker)
    prices = add_universe_metadata(prices)
    signals = add_universe_metadata(signals)
    regime = build_spy_regime(prices)
    signals = signals.merge(regime, on="Date", how="left")
    open_px = prices.pivot_table(index="Date", columns="ticker", values="Open", aggfunc="first").sort_index()
    close_px = prices.pivot_table(index="Date", columns="ticker", values="Close", aggfunc="first").sort_index()
    close_spy = prices.groupby("Date")["close_spy"].first().sort_index()
    return Context(signals, prices, open_px, close_px, close_spy, sorted(signals["Date"].dropna().unique()), cfg)


def official_champion_metrics() -> dict[str, Any]:
    cfg = config()
    root = PHASE3_ROOT / "backtests" / cfg["champion_strategy"]
    metrics = load_json(root / "metrics.json")
    metrics["baseline_source"] = "official_phase3_phase4"
    metrics["cost_model_used"] = cfg["cost_model_used"]
    return metrics


def official_champion_equity() -> pd.DataFrame:
    cfg = config()
    return pd.read_csv(PHASE3_ROOT / "backtests" / cfg["champion_strategy"] / "equity_curve.csv", parse_dates=["Date"])


def exposure_ma100_ma200(day: pd.DataFrame, missing: float) -> float:
    if day.empty:
        return missing
    row = day.iloc[0]
    vals = [row.get("spy_close"), row.get("spy_sma100"), row.get("spy_sma200")]
    if not all(pd.notna(v) and np.isfinite(float(v)) for v in vals):
        return missing
    close, sma100, sma200 = map(float, vals)
    if close > sma100 and sma100 > sma200:
        return 1.0
    if close > sma200:
        return 0.60
    return 0.30


def select_low_turnover(day: pd.DataFrame, previous: set[str], top_n: int, keep_rank: int) -> pd.DataFrame:
    day = day.sort_values(["daily_rank", "ticker"]).copy()
    keep = day[(day["ticker"].isin(previous)) & (day["daily_rank"] <= keep_rank) & (day.get("final_signal", "HOLD") != "SELL")]
    fill = day[~day["ticker"].isin(keep["ticker"])].head(max(0, top_n - len(keep)))
    return pd.concat([keep, fill], ignore_index=True).drop_duplicates("ticker").sort_values(["daily_rank", "ticker"]).head(top_n)


def metric_from_equity(eq: pd.DataFrame, trades: pd.DataFrame, cfg: dict[str, Any], name: str) -> dict[str, Any]:
    period = eq["period_return"].iloc[1:].astype(float) if len(eq) > 1 else pd.Series(dtype=float)
    initial = float(eq["equity"].iloc[0]) if len(eq) else float(cfg["initial_capital"])
    ending = float(eq["equity"].iloc[-1]) if len(eq) else initial
    total_return = ending / initial - 1.0
    start = pd.to_datetime(eq["Date"]).dropna().min() if len(eq) else pd.NaT
    end = pd.to_datetime(eq["Date"]).dropna().max() if len(eq) else pd.NaT
    years = max((end - start).days / 365.25, 1e-9) if pd.notna(start) and pd.notna(end) else math.nan
    cagr = (1.0 + total_return) ** (1.0 / years) - 1.0 if total_return > -1 else math.nan
    periods_per_year = 252.0 / int(cfg.get("rebalance_days", 5))
    vol = float(period.std(ddof=0) * math.sqrt(periods_per_year)) if len(period) else math.nan
    sharpe = float(cagr / vol) if vol and np.isfinite(vol) and vol > 0 else math.nan
    dd = eq["equity"] / eq["equity"].cummax() - 1.0 if len(eq) else pd.Series(dtype=float)
    spy_return = float((1.0 + eq["spy_period_return"].iloc[1:].fillna(0.0)).prod() - 1.0) if "spy_period_return" in eq else math.nan
    ew_return = float((1.0 + eq["equal_weight_period_return"].iloc[1:].fillna(0.0)).prod() - 1.0) if "equal_weight_period_return" in eq else math.nan
    return {
        "universe_name": name,
        "total_return": float(total_return),
        "cagr": float(cagr),
        "annualized_return": float(cagr),
        "annualized_volatility": vol,
        "sharpe": sharpe,
        "max_drawdown": float(dd.min()) if len(dd) else math.nan,
        "turnover": float(eq["turnover"].iloc[1:].mean()) if len(eq) > 1 else math.nan,
        "trades": int(len(trades)),
        "number_of_trades": int(len(trades)),
        "exposure_average": float(eq["exposure"].iloc[1:].mean()) if len(eq) > 1 else math.nan,
        "spy_return": spy_return,
        "equal_weight_universe_return": ew_return,
        "excess_vs_spy": float(total_return - spy_return) if np.isfinite(spy_return) else math.nan,
        "excess_vs_equal_weight": float(total_return - ew_return) if np.isfinite(ew_return) else math.nan,
    }


def benchmark_returns(ctx: Context, entry_date, exit_date) -> tuple[float, float]:
    spy_ret = np.nan
    if entry_date in ctx.close_spy.index and exit_date in ctx.close_spy.index and ctx.close_spy.loc[entry_date] > 0:
        spy_ret = float(ctx.close_spy.loc[exit_date] / ctx.close_spy.loc[entry_date] - 1.0)
    if entry_date not in ctx.open_px.index or exit_date not in ctx.open_px.index:
        return spy_ret, np.nan
    entry = ctx.open_px.loc[entry_date].where(ctx.open_px.loc[entry_date] > 0, ctx.close_px.loc[entry_date])
    exit_ = ctx.open_px.loc[exit_date].where(ctx.open_px.loc[exit_date] > 0, ctx.close_px.loc[exit_date])
    rets = (exit_ / entry - 1.0).replace([np.inf, -np.inf], np.nan).dropna()
    return spy_ret, float(rets.mean()) if len(rets) else np.nan


def universe_sets(universe: pd.DataFrame) -> dict[pd.Timestamp, set[str]]:
    out: dict[pd.Timestamp, set[str]] = {}
    if universe.empty:
        return out
    tmp = universe.copy()
    tmp["date"] = pd.to_datetime(tmp["date"]).dt.tz_localize(None)
    tmp["ticker"] = tmp["ticker"].map(normalize_ticker)
    tmp = tmp[tmp["in_universe"].astype(bool)]
    for d, g in tmp.groupby("date", sort=True):
        out[pd.Timestamp(d)] = set(g["ticker"])
    return out


def simulate_with_universe(ctx: Context, universe: pd.DataFrame, name: str, universe_type: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    cfg = ctx.cfg
    eligible = universe_sets(universe)
    rb = int(cfg["rebalance_days"])
    dates = ctx.dates[::rb]
    equity = float(cfg["initial_capital"])
    previous_weights: dict[str, float] = {}
    top_n = int(cfg["top_n"])
    keep_rank = int(cfg["keep_rank"])
    max_w = float(cfg["max_position_weight"])
    cost = float(cfg["cost_per_turnover"])
    rows = [{"Date": dates[0], "equity": equity, "period_return": 0.0, "gross_return": 0.0, "cost_return": 0.0, "turnover": 0.0, "exposure": 0.0, "spy_period_return": 0.0, "equal_weight_period_return": 0.0, "eligible_ticker_count": len(eligible.get(pd.Timestamp(dates[0]), set()))}]
    trades = []
    positions = []
    for i in range(len(dates) - 2):
        signal_date, entry_date, exit_date = pd.Timestamp(dates[i]), pd.Timestamp(dates[i + 1]), pd.Timestamp(dates[i + 2])
        allowed = eligible.get(signal_date, set())
        day = ctx.signals[ctx.signals["Date"] == signal_date]
        if allowed:
            day = day[day["ticker"].isin(allowed)]
        else:
            day = day.iloc[0:0]
        selected = select_low_turnover(day, set(previous_weights), top_n, keep_rank)
        exposure = exposure_ma100_ma200(day, float(cfg["missing_regime_exposure"])) if not day.empty else 0.0
        weights = {}
        if not selected.empty and exposure > 0:
            w = min(max_w, exposure / len(selected))
            weights = {t: w for t in selected["ticker"].tolist()}
            total = sum(weights.values())
            if total > exposure and total > 0:
                weights = {k: v / total * exposure for k, v in weights.items()}
        turnover = sum(abs(weights.get(t, 0.0) - previous_weights.get(t, 0.0)) for t in set(weights) | set(previous_weights))
        gross = 0.0
        if weights:
            tickers = list(weights)
            entry = ctx.open_px.loc[entry_date].reindex(tickers) if entry_date in ctx.open_px.index else pd.Series(dtype=float)
            exit_ = ctx.open_px.loc[exit_date].reindex(tickers) if exit_date in ctx.open_px.index else pd.Series(dtype=float)
            entry_close = ctx.close_px.loc[entry_date].reindex(tickers) if entry_date in ctx.close_px.index else pd.Series(dtype=float)
            exit_close = ctx.close_px.loc[exit_date].reindex(tickers) if exit_date in ctx.close_px.index else pd.Series(dtype=float)
            entry = entry.where(entry > 0, entry_close)
            exit_ = exit_.where(exit_ > 0, exit_close)
            returns = (exit_ / entry - 1.0).replace([np.inf, -np.inf], np.nan)
            weights_s = pd.Series(weights, dtype=float).reindex(tickers)
            valid = returns.dropna().index
            gross = float((returns.loc[valid] * weights_s.loc[valid]).sum()) if len(valid) else 0.0
            day_idx = day.drop_duplicates("ticker").set_index("ticker")
            for ticker in valid:
                row = day_idx.loc[ticker] if ticker in day_idx.index else pd.Series(dtype=object)
                trades.append({"universe_name": name, "signal_date": signal_date, "entry_date": entry_date, "exit_date": exit_date, "ticker": ticker, "sector": row.get("sector", ""), "daily_rank": row.get("daily_rank", np.nan), "weight": float(weights_s.loc[ticker]), "gross_return": float(returns.loc[ticker])})
                positions.append({"universe_name": name, "Date": entry_date, "ticker": ticker, "sector": row.get("sector", ""), "weight": float(weights_s.loc[ticker]), "signal_date": signal_date})
        spy_ret, ew_ret = benchmark_returns(ctx, entry_date, exit_date)
        net = gross - cost * turnover
        equity *= max(0.0, 1.0 + net)
        rows.append({"Date": exit_date, "equity": equity, "period_return": net, "gross_return": gross, "cost_return": cost * turnover, "turnover": turnover, "exposure": sum(weights.values()), "spy_period_return": spy_ret, "equal_weight_period_return": ew_ret, "eligible_ticker_count": len(allowed)})
        previous_weights = weights
    eq = pd.DataFrame(rows)
    tr = pd.DataFrame(trades)
    pos = pd.DataFrame(positions)
    metrics = metric_from_equity(eq, tr, cfg, name)
    official = official_champion_metrics()
    metrics.update({
        "universe_type": universe_type,
        "official_champion_return": float(official["total_return"]),
        "return_capture_vs_official": float(metrics["total_return"] / official["total_return"]) if official.get("total_return") else math.nan,
        "average_eligible_ticker_count": float(eq["eligible_ticker_count"].iloc[1:].mean()) if len(eq) > 1 else math.nan,
        "min_eligible_ticker_count": int(eq["eligible_ticker_count"].iloc[1:].min()) if len(eq) > 1 else 0,
        "max_eligible_ticker_count": int(eq["eligible_ticker_count"].iloc[1:].max()) if len(eq) > 1 else 0,
        "baseline_source": "phase6_recomputed_with_universe_filter",
        "cost_model_used": cfg["cost_model_used"],
    })
    return eq, tr, pos, metrics


def save_backtest(name: str, eq: pd.DataFrame, tr: pd.DataFrame, pos: pd.DataFrame, metrics: dict[str, Any]) -> None:
    out = PHASE6_ROOT / "tables" / name
    out.mkdir(parents=True, exist_ok=True)
    eq.to_csv(out / "equity_curve.csv", index=False)
    tr.to_csv(out / "trades.csv", index=False)
    pos.to_csv(out / "positions.csv", index=False)
    write_json(metrics, out / "metrics.json")


def save_line_chart(series: dict[str, pd.DataFrame], y: str, path: Path, title: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    path.parent.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(12, 6))
    for name, df in series.items():
        if not df.empty and y in df.columns:
            x = pd.to_datetime(df["Date"])
            vals = df[y]
            if y == "equity":
                vals = vals / vals.iloc[0]
            plt.plot(x, vals, label=name)
    plt.title(title)
    plt.legend()
    plt.tight_layout()
    plt.savefig(path)
    plt.close()


def compile_new_scripts() -> tuple[bool, str]:
    proc = subprocess.run([sys.executable, "-m", "py_compile", *[str(ROOT / p) for p in NEW_PHASE6_SCRIPTS]], cwd=ROOT, text=True, capture_output=True)
    return proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


def run_step(script: str) -> tuple[bool, float, str]:
    start = time.time()
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT, text=True, capture_output=True)
    return proc.returncode == 0, time.time() - start, (proc.stdout or "") + (proc.stderr or "")
