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

PHASE5_2_ROOT = ROOT / "SERIOUS_RISK_PHASE5_2"
PHASE3_ROOT = ROOT / "SERIOUS_RISK_PHASE3"
PHASE4_ROOT = ROOT / "SERIOUS_RISK_PHASE4"

NEW_PHASE5_2_SCRIPTS = [
    "scripts/risk_21_fixed_signal_attribution.py",
    "scripts/risk_22_fixed_lagged_signal_diagnosis.py",
    "scripts/risk_23_fixed_model_vs_regime_ablation.py",
    "scripts/risk_24_phase5_2_go_no_go.py",
    "scripts/risk_phase5_2_run_all.py",
    "scripts/risk_phase5_2_dashboard.py",
    "scripts/risk_phase5_2_utils.py",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_dirs() -> None:
    for name in ["config", "reports", "tables", "charts", "audit", "logs"]:
        (PHASE5_2_ROOT / name).mkdir(parents=True, exist_ok=True)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=str), encoding="utf-8")


def log(message: str, name: str = "phase5_2.log") -> None:
    ensure_dirs()
    line = f"{now_iso()} {message}"
    with (PHASE5_2_ROOT / "logs" / name).open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def config() -> dict[str, Any]:
    ensure_dirs()
    path = PHASE5_2_ROOT / "config" / "phase5_2_config.json"
    return load_json(path)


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
    cols = [
        "Date", "ticker", "Open", "Close", "future_return_5d", "close_spy",
        "close_spy_return_20d", "vix_close", "pct_above_sma200", "volatility_20d",
    ]
    prices = pd.read_parquet(DATA_ROOT / "ml_ready" / "test.parquet", columns=cols)
    prices["Date"] = pd.to_datetime(prices["Date"]).dt.tz_localize(None)
    prices = add_universe_metadata(prices)
    signals = add_universe_metadata(signals)
    regime = build_spy_regime(prices)
    signals = signals.merge(regime, on="Date", how="left")
    open_px = prices.pivot_table(index="Date", columns="ticker", values="Open", aggfunc="first").sort_index()
    close_px = prices.pivot_table(index="Date", columns="ticker", values="Close", aggfunc="first").sort_index()
    close_spy = prices.groupby("Date")["close_spy"].first().sort_index()
    return Context(signals, prices, open_px, close_px, close_spy, sorted(signals["Date"].dropna().unique()), cfg)


def official_champion() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    cfg = config()
    champion = cfg["champion_strategy"]
    root = PHASE3_ROOT / "backtests" / champion
    eq = pd.read_csv(root / "equity_curve.csv", parse_dates=["Date"])
    tr = pd.read_csv(root / "trades.csv", parse_dates=["signal_date", "entry_date", "exit_date"])
    pos = pd.read_csv(root / "positions.csv", parse_dates=["Date", "signal_date"])
    metrics = load_json(root / "metrics.json")
    metrics["variant"] = "CHAMPION_OFFICIAL"
    metrics["baseline_source"] = "official_phase3_phase4"
    metrics["cost_model_used"] = "phase4_realistic_cost_per_turnover_0.001"
    metrics["reliability_flag"] = "official"
    return eq, tr, pos, metrics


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


def rerank(signals: pd.DataFrame, score: pd.Series) -> pd.DataFrame:
    out = signals.copy()
    out["_rank_score"] = score
    parts = []
    for _, g in out.groupby("Date", sort=True):
        g = g.sort_values(["_rank_score", "ticker"], ascending=[False, True]).copy()
        g["daily_rank"] = range(1, len(g) + 1)
        g["daily_rank_pct"] = g["daily_rank"] / max(len(g), 1)
        parts.append(g)
    return pd.concat(parts, ignore_index=True)


def transform_signals(signals: pd.DataFrame, rank_mode: str, seed: int = 42, lag: int = 1) -> pd.DataFrame:
    out = signals.copy()
    rng = np.random.default_rng(seed)
    if rank_mode == "champion":
        return out
    if rank_mode == "random":
        return rerank(out, pd.Series(rng.normal(size=len(out)), index=out.index))
    if rank_mode in {"inverted", "bottom20"}:
        return rerank(out, pd.to_numeric(out["daily_rank"], errors="coerce"))
    if rank_mode == "lagged":
        tmp = out.sort_values(["ticker", "Date"]).copy()
        score_col = "signal_score" if "signal_score" in tmp.columns else "probability_top_20pct"
        score = tmp.groupby("ticker")[score_col].shift(lag).fillna(tmp[score_col].median())
        tmp["_score"] = score
        return rerank(tmp, tmp["_score"])
    return out


def select_positions(day: pd.DataFrame, previous: set[str], mode: str, top_n: int, keep_rank: int) -> pd.DataFrame:
    day = day.sort_values(["daily_rank", "ticker"]).copy()
    if mode == "all":
        return day.copy()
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
    mdd = float((eq["equity"] / eq["equity"].cummax() - 1.0).min()) if len(eq) else math.nan
    spy_return = float((1.0 + eq["spy_period_return"].iloc[1:].fillna(0.0)).prod() - 1.0) if "spy_period_return" in eq else math.nan
    ew_return = float((1.0 + eq["equal_weight_period_return"].iloc[1:].fillna(0.0)).prod() - 1.0) if "equal_weight_period_return" in eq else math.nan
    return {
        "variant": name,
        "strategy": name,
        "total_return": float(total_return),
        "cagr": float(cagr),
        "annualized_return": float(cagr),
        "annualized_volatility": vol,
        "sharpe": sharpe,
        "max_drawdown": mdd,
        "turnover": float(eq["turnover"].iloc[1:].mean()) if len(eq) > 1 else math.nan,
        "turnover_average": float(eq["turnover"].iloc[1:].mean()) if len(eq) > 1 else math.nan,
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


def simulate_variant(
    ctx: Context,
    name: str,
    rank_mode: str,
    regime: bool = True,
    selection_mode: str = "topn",
    lag: int = 1,
    seed: int = 42,
    rebalance_days: int | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    cfg = ctx.cfg
    signals = transform_signals(ctx.signals, rank_mode, seed=seed, lag=lag)
    rb = int(rebalance_days or cfg.get("rebalance_days", 5))
    dates = ctx.dates[::rb]
    equity = float(cfg["initial_capital"])
    previous_weights: dict[str, float] = {}
    top_n = int(cfg["top_n"])
    keep_rank = int(cfg["keep_rank"])
    max_w = float(cfg["max_position_weight"])
    cost = float(cfg["cost_per_turnover"])
    rows = [{"Date": dates[0], "equity": equity, "period_return": 0.0, "gross_return": 0.0, "cost_return": 0.0, "turnover": 0.0, "exposure": 0.0, "spy_period_return": 0.0, "equal_weight_period_return": 0.0}]
    trades = []
    positions = []
    for i in range(len(dates) - 2):
        signal_date, entry_date, exit_date = dates[i], dates[i + 1], dates[i + 2]
        day = signals[signals["Date"] == signal_date]
        selected = select_positions(day, set(previous_weights), selection_mode, top_n, keep_rank)
        exposure = exposure_ma100_ma200(day, float(cfg["missing_regime_exposure"])) if regime else 1.0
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
                trades.append({"strategy": name, "signal_date": signal_date, "entry_date": entry_date, "exit_date": exit_date, "ticker": ticker, "sector": row.get("sector", ""), "daily_rank": row.get("daily_rank", np.nan), "weight": float(weights_s.loc[ticker]), "gross_return": float(returns.loc[ticker])})
                positions.append({"strategy": name, "Date": entry_date, "ticker": ticker, "sector": row.get("sector", ""), "weight": float(weights_s.loc[ticker]), "signal_date": signal_date})
        spy_ret, ew_ret = benchmark_returns(ctx, entry_date, exit_date)
        net = gross - cost * turnover
        equity *= max(0.0, 1.0 + net)
        rows.append({"Date": exit_date, "equity": equity, "period_return": net, "gross_return": gross, "cost_return": cost * turnover, "turnover": turnover, "exposure": sum(weights.values()), "spy_period_return": spy_ret, "equal_weight_period_return": ew_ret})
        previous_weights = weights
    eq = pd.DataFrame(rows)
    tr = pd.DataFrame(trades)
    pos = pd.DataFrame(positions)
    metrics = metric_from_equity(eq, tr, cfg, name)
    metrics.update({
        "baseline_source": "recomputed_with_phase4_engine",
        "cost_model_used": "phase4_realistic_cost_per_turnover_0.001",
        "reliability_flag": "diagnostic_recomputed",
        "rank_mode": rank_mode,
        "regime_used": regime,
        "selection_mode": selection_mode,
    })
    return eq, tr, pos, metrics


def save_variant(name: str, eq: pd.DataFrame, tr: pd.DataFrame, pos: pd.DataFrame, metrics: dict[str, Any]) -> None:
    out = PHASE5_2_ROOT / "tables" / name
    out.mkdir(parents=True, exist_ok=True)
    eq.to_csv(out / "equity_curve.csv", index=False)
    tr.to_csv(out / "trades.csv", index=False)
    pos.to_csv(out / "positions.csv", index=False)
    write_json(metrics, out / "metrics.json")


def save_chart(df: pd.DataFrame, x: str, y: list[str], path: Path, title: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    path.parent.mkdir(parents=True, exist_ok=True)
    ax = df.plot(kind="bar", x=x, y=y, figsize=(12, 6), title=title)
    ax.axhline(0, color="black", linewidth=0.8)
    plt.tight_layout()
    plt.savefig(path)
    plt.close()


def compile_new_scripts() -> tuple[bool, str]:
    proc = subprocess.run([sys.executable, "-m", "py_compile", *[str(ROOT / p) for p in NEW_PHASE5_2_SCRIPTS]], cwd=ROOT, text=True, capture_output=True)
    return proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


def run_step(script: str) -> tuple[bool, float, str]:
    start = time.time()
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT, text=True, capture_output=True)
    return proc.returncode == 0, time.time() - start, (proc.stdout or "") + (proc.stderr or "")
