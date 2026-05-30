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

from risk_phase4_utils import (
    ROOT,
    DATA_ROOT,
    SERIOUS_ROOT,
    build_spy_regime,
    metrics_from_equity,
    price_return,
    benchmark_period_returns,
    save_chart,
)

PHASE5_ROOT = ROOT / "SERIOUS_RISK_PHASE5"
PHASE3_ROOT = ROOT / "SERIOUS_RISK_PHASE3"
PHASE4_ROOT = ROOT / "SERIOUS_RISK_PHASE4"

NEW_PHASE5_SCRIPTS = [
    "scripts/risk_12_point_in_time_constituents_audit.py",
    "scripts/risk_13_survivorship_sensitivity_test.py",
    "scripts/risk_14_signal_attribution_analysis.py",
    "scripts/risk_15_lagged_signal_diagnosis.py",
    "scripts/risk_16_model_vs_regime_ablation.py",
    "scripts/risk_17_phase5_go_no_go.py",
    "scripts/risk_phase5_run_all.py",
    "scripts/risk_phase5_dashboard.py",
    "scripts/risk_phase5_utils.py",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_phase5_dirs() -> None:
    for name in ["config", "reports", "tables", "charts", "audit", "data_requirements", "logs"]:
        (PHASE5_ROOT / name).mkdir(parents=True, exist_ok=True)


def log_event(message: str, log_name: str = "phase5.log") -> None:
    ensure_phase5_dirs()
    line = f"{now_iso()} {message}"
    with (PHASE5_ROOT / "logs" / log_name).open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=str), encoding="utf-8")


def config() -> dict[str, Any]:
    ensure_phase5_dirs()
    path = PHASE5_ROOT / "config" / "phase5_config.json"
    if not path.exists():
        src = ROOT / "SERIOUS_RISK_PHASE5" / "config" / "phase5_config.json"
        if src.exists():
            path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return load_json(path)


def discover_inputs(cfg: dict[str, Any] | None = None) -> dict[str, Path]:
    cfg = cfg or config()
    champion = cfg["champion_strategy"]
    phase3 = ROOT / cfg.get("phase3_dir", "SERIOUS_RISK_PHASE3")
    phase4 = ROOT / cfg.get("phase4_dir", "SERIOUS_RISK_PHASE4")
    candidates = {
        "champion_equity": [phase3 / "backtests" / champion / "equity_curve.csv"],
        "champion_trades": [phase3 / "backtests" / champion / "trades.csv"],
        "champion_positions": [phase3 / "backtests" / champion / "positions.csv"],
        "champion_predictions": [SERIOUS_ROOT / "predictions" / "test" / "champion_test_predictions.parquet"],
        "phase3_summary": [phase3 / "reports" / "regime_strategy_summary.csv"],
        "phase4_decision": [phase4 / "audit" / "go_no_go_decision.json"],
        "phase4_negative_controls": [phase4 / "tables" / "negative_controls.csv"],
        "phase4_survivorship": [phase4 / "audit" / "survivorship_bias_audit.json"],
        "test_data": [DATA_ROOT / "ml_ready" / "test.parquet"],
        "universe": [DATA_ROOT / "universe" / "sp500_current_constituents.csv"],
    }
    found: dict[str, Path] = {}
    for key, paths in candidates.items():
        existing = [p for p in paths if p.exists()]
        if existing:
            found[key] = max(existing, key=lambda p: p.stat().st_mtime)
    write_json({k: str(v) for k, v in found.items()}, PHASE5_ROOT / "audit" / "input_discovery.json")
    return found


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


@dataclass
class BacktestContext:
    signals: pd.DataFrame
    prices: pd.DataFrame
    open_px: pd.DataFrame
    close_px: pd.DataFrame
    close_spy: pd.Series
    dates: list
    cfg: dict[str, Any]


def load_context(cfg: dict[str, Any] | None = None) -> BacktestContext:
    cfg = cfg or config()
    paths = discover_inputs(cfg)
    signals = pd.read_parquet(paths["champion_predictions"])
    signals["Date"] = pd.to_datetime(signals["Date"]).dt.tz_localize(None)
    cols = [
        "Date", "ticker", "Open", "Close", "future_return_5d", "close_spy",
        "close_spy_return_20d", "vix_close", "pct_above_sma200", "volatility_20d",
    ]
    prices = pd.read_parquet(paths["test_data"], columns=cols)
    prices["Date"] = pd.to_datetime(prices["Date"]).dt.tz_localize(None)
    prices = add_universe_metadata(prices)
    signals = add_universe_metadata(signals)
    regime = build_spy_regime(prices)
    signals = signals.merge(regime, on="Date", how="left")
    open_px = prices.pivot_table(index="Date", columns="ticker", values="Open", aggfunc="first").sort_index()
    close_px = prices.pivot_table(index="Date", columns="ticker", values="Close", aggfunc="first").sort_index()
    close_spy = prices.groupby("Date")["close_spy"].first().sort_index()
    return BacktestContext(signals, prices, open_px, close_px, close_spy, sorted(signals["Date"].dropna().unique()), cfg)


def exposure_regime(day: pd.DataFrame, mode: str) -> float:
    if mode == "none":
        return 1.0
    if day.empty:
        return 0.50
    row = day.iloc[0]
    vals = [row.get("spy_close"), row.get("spy_sma100"), row.get("spy_sma200")]
    if not all(pd.notna(v) and np.isfinite(float(v)) for v in vals):
        return 0.50
    close, sma100, sma200 = map(float, vals)
    if close > sma100 and sma100 > sma200:
        return 1.0
    if close > sma200:
        return 0.60
    return 0.30


def rerank(signals: pd.DataFrame, score: pd.Series) -> pd.DataFrame:
    out = signals.copy()
    out["_rank_score"] = score
    pieces = []
    for _, g in out.groupby("Date", sort=True):
        g = g.sort_values(["_rank_score", "ticker"], ascending=[False, True]).copy()
        g["daily_rank"] = range(1, len(g) + 1)
        g["daily_rank_pct"] = g["daily_rank"] / max(len(g), 1)
        pieces.append(g)
    return pd.concat(pieces, ignore_index=True)


def transform_signals(signals: pd.DataFrame, rank_mode: str, seed: int = 42, lag: int = 1) -> pd.DataFrame:
    out = signals.copy()
    rng = np.random.default_rng(seed)
    if rank_mode == "champion":
        return out
    if rank_mode == "random":
        return rerank(out, pd.Series(rng.normal(size=len(out)), index=out.index))
    if rank_mode == "inverted" or rank_mode == "bottom20":
        return rerank(out, pd.to_numeric(out["daily_rank"], errors="coerce"))
    if rank_mode == "lagged":
        tmp = out.sort_values(["ticker", "Date"]).copy()
        score = tmp.groupby("ticker")["signal_score"].shift(lag).fillna(tmp["signal_score"].median())
        tmp["_score"] = score
        return rerank(tmp, tmp["_score"])
    if rank_mode == "previous_day":
        tmp = out.sort_values(["ticker", "Date"]).copy()
        score = tmp.groupby("ticker")["signal_score"].shift(1).fillna(tmp["signal_score"].median())
        tmp["_score"] = score
        return rerank(tmp, tmp["_score"])
    if rank_mode == "sector_random":
        parts = []
        for _, g in out.groupby(["Date", "sector"], dropna=False, sort=True):
            g = g.copy()
            g["_sector_random"] = rng.normal(size=len(g))
            parts.append(g)
        tmp = pd.concat(parts, ignore_index=True)
        return rerank(tmp, tmp["_sector_random"])
    return out


def select_positions(day: pd.DataFrame, previous: set[str], selection_mode: str, top_n: int, keep_rank: int) -> pd.DataFrame:
    day = day.sort_values(["daily_rank", "ticker"]).copy()
    if selection_mode == "all":
        return day.copy()
    keep = day[(day["ticker"].isin(previous)) & (day["daily_rank"] <= keep_rank) & (day.get("final_signal", "HOLD") != "SELL")]
    fill = day[~day["ticker"].isin(keep["ticker"])].head(max(0, top_n - len(keep)))
    return pd.concat([keep, fill], ignore_index=True).drop_duplicates("ticker").sort_values(["daily_rank", "ticker"]).head(top_n)


def simulate_variant(
    ctx: BacktestContext,
    name: str,
    rank_mode: str = "champion",
    regime_mode: str = "ma100_ma200",
    selection_mode: str = "topn",
    rebalance_days: int | None = None,
    lag: int = 1,
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    cfg = ctx.cfg
    signals = transform_signals(ctx.signals, rank_mode, seed=seed, lag=lag)
    rb = int(rebalance_days or cfg.get("rebalance_days", 5))
    dates = ctx.dates[::rb]
    equity = float(cfg.get("initial_capital", 10000.0))
    previous_weights: dict[str, float] = {}
    top_n = int(cfg.get("top_n", 20))
    keep_rank = int(cfg.get("keep_rank", 50))
    cost = float(cfg.get("cost_per_turnover", 0.001))
    max_w = float(cfg.get("max_position_weight", 0.10))
    rows = [{"Date": dates[0], "equity": equity, "period_return": 0.0, "gross_return": 0.0, "cost_return": 0.0, "turnover": 0.0, "exposure": 0.0, "spy_period_return": 0.0, "equal_weight_period_return": 0.0}]
    trades = []
    positions = []
    for i in range(len(dates) - 2):
        signal_date, entry_date, exit_date = dates[i], dates[i + 1], dates[i + 2]
        day = signals[signals["Date"] == signal_date]
        selected = select_positions(day, set(previous_weights), selection_mode, top_n, keep_rank)
        exposure = exposure_regime(day, regime_mode)
        if selected.empty:
            weights = {}
        else:
            w = min(max_w, exposure / len(selected))
            weights = {t: w for t in selected["ticker"].tolist()}
            total = sum(weights.values())
            if total > exposure and total > 0:
                weights = {k: v / total * exposure for k, v in weights.items()}
        turnover = sum(abs(weights.get(t, 0.0) - previous_weights.get(t, 0.0)) for t in set(weights) | set(previous_weights))
        gross = 0.0
        if weights:
            tickers = list(weights)
            day_idx = day.drop_duplicates("ticker").set_index("ticker") if "ticker" in day.columns else pd.DataFrame()
            entry_row = ctx.open_px.loc[entry_date].reindex(tickers) if entry_date in ctx.open_px.index else pd.Series(dtype=float)
            exit_row = ctx.close_px.loc[exit_date].reindex(tickers) if exit_date in ctx.close_px.index else pd.Series(dtype=float)
            returns = (exit_row / entry_row - 1.0).replace([np.inf, -np.inf], np.nan)
            weights_s = pd.Series(weights, dtype=float).reindex(tickers)
            valid = returns.dropna().index
            gross = float((returns.loc[valid] * weights_s.loc[valid]).sum()) if len(valid) else 0.0
            for ticker in valid:
                row = day_idx.loc[ticker] if ticker in day_idx.index else pd.Series(dtype=object)
                trades.append({"strategy": name, "signal_date": signal_date, "entry_date": entry_date, "exit_date": exit_date, "ticker": ticker, "sector": row.get("sector", ""), "weight": float(weights_s.loc[ticker]), "gross_return": float(returns.loc[ticker])})
                positions.append({"strategy": name, "Date": entry_date, "ticker": ticker, "sector": row.get("sector", ""), "weight": float(weights_s.loc[ticker]), "signal_date": signal_date})
        spy_ret, ew_ret = benchmark_period_returns(ctx.open_px, ctx.close_px, ctx.close_spy, entry_date, exit_date)
        net = gross - cost * turnover
        equity *= max(0.0, 1.0 + net)
        rows.append({"Date": exit_date, "equity": equity, "period_return": net, "gross_return": gross, "cost_return": cost * turnover, "turnover": turnover, "exposure": sum(weights.values()), "spy_period_return": spy_ret, "equal_weight_period_return": ew_ret})
        previous_weights = weights
    eq = pd.DataFrame(rows)
    tr = pd.DataFrame(trades)
    pos = pd.DataFrame(positions)
    metrics = metrics_from_equity(eq, tr, cfg, name)
    metrics["variant"] = name
    metrics["rank_mode"] = rank_mode
    metrics["regime_mode"] = regime_mode
    metrics["selection_mode"] = selection_mode
    return eq, tr, pos, metrics


def save_outputs(name: str, eq: pd.DataFrame, tr: pd.DataFrame, pos: pd.DataFrame, metrics: dict[str, Any]) -> None:
    out = PHASE5_ROOT / "tables" / name
    out.mkdir(parents=True, exist_ok=True)
    eq.to_csv(out / "equity_curve.csv", index=False)
    tr.to_csv(out / "trades.csv", index=False)
    pos.to_csv(out / "positions.csv", index=False)
    write_json(metrics, out / "metrics.json")


def compile_new_scripts() -> tuple[bool, str]:
    cmd = [sys.executable, "-m", "py_compile"] + [str(ROOT / p) for p in NEW_PHASE5_SCRIPTS]
    proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
    return proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


def run_step(script: str) -> tuple[bool, float, str]:
    started = time.time()
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT, text=True, capture_output=True)
    return proc.returncode == 0, time.time() - started, (proc.stdout or "") + (proc.stderr or "")
