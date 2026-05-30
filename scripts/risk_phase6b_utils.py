#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from risk_phase6_utils import (
    ROOT,
    DATA_ROOT,
    SERIOUS_ROOT,
    PHASE3_ROOT,
    build_spy_regime,
    exposure_ma100_ma200,
    metric_from_equity,
    official_champion_equity,
    official_champion_metrics,
    select_low_turnover,
)

PHASE6B_ROOT = ROOT / "SERIOUS_RISK_PHASE6B_FREE_PIT"

NEW_PHASE6B_SCRIPTS = [
    "scripts/risk_phase6b_utils.py",
    "scripts/risk_29_free_pit_source_collector.py",
    "scripts/risk_30_free_pit_source_normalizer.py",
    "scripts/risk_31_free_pit_cross_source_audit.py",
    "scripts/risk_32_build_free_point_in_time_universe.py",
    "scripts/risk_33_rerun_phase6_with_free_pit.py",
    "scripts/risk_34_phase6b_free_pit_go_no_go.py",
    "scripts/risk_phase6b_run_all.py",
    "scripts/risk_phase6b_dashboard.py",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_dirs() -> None:
    for name in ["config", "raw_sources", "tables", "audit", "reports", "charts", "logs"]:
        (PHASE6B_ROOT / name).mkdir(parents=True, exist_ok=True)


def log(message: str, name: str = "phase6b.log") -> None:
    ensure_dirs()
    line = f"{now_iso()} {message}"
    with (PHASE6B_ROOT / "logs" / name).open("a", encoding="utf-8") as fh:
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
    return load_json(PHASE6B_ROOT / "config" / "phase6b_config.json")


def normalize_ticker(ticker: Any) -> str:
    s = str(ticker).strip().upper()
    s = re.sub(r"\s+", "", s)
    s = s.replace(".", "-").replace("/", "-")
    return s


def split_tickers(value: Any) -> list[str]:
    if pd.isna(value):
        return []
    text = str(value).strip()
    text = text.replace("[", "").replace("]", "").replace("'", "").replace('"', "")
    parts = re.split(r"[,;|\s]+", text)
    return sorted({normalize_ticker(p) for p in parts if p and p.upper() not in {"NAN", "NONE", "-", "—"}})


def safe_download(url: str, dest: Path, timeout: int = 30) -> tuple[bool, str]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "PaperBotPhase6B/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        dest.write_bytes(data)
        return True, ""
    except Exception as exc:
        return False, str(exc)


def inspect_table(path: Path) -> dict[str, Any]:
    out: dict[str, Any] = {"rows": 0, "columns": [], "date_min": None, "date_max": None, "ticker_count": None, "schema_detected": "unknown"}
    try:
        if path.suffix.lower() == ".csv":
            df = pd.read_csv(path)
        elif path.suffix.lower() in {".html", ".htm"}:
            tables = pd.read_html(path)
            df = tables[0] if tables else pd.DataFrame()
        elif path.suffix.lower() == ".parquet":
            df = pd.read_parquet(path)
        elif path.suffix.lower() == ".json":
            df = pd.read_json(path)
        else:
            return out
    except Exception as exc:
        out["warning"] = str(exc)
        return out
    out["rows"] = int(len(df))
    out["columns"] = [str(c) for c in df.columns]
    date_col = find_date_col(df)
    if date_col:
        d = pd.to_datetime(df[date_col], errors="coerce").dropna()
        if len(d):
            out["date_min"] = str(d.min().date())
            out["date_max"] = str(d.max().date())
    ticker_cols = [c for c in df.columns if any(x in str(c).lower() for x in ["ticker", "symbol", "added", "removed", "constituent"])]
    tickers: set[str] = set()
    for c in ticker_cols[:5]:
        for v in df[c].dropna().head(5000):
            tickers.update(split_tickers(v))
    out["ticker_count"] = len(tickers) if tickers else None
    out["schema_detected"] = detect_schema(df)
    return out


def find_date_col(df: pd.DataFrame) -> str | None:
    for c in df.columns:
        low = str(c).lower()
        if low in {"date", "asof", "as_of", "timestamp"} or "date" in low:
            return c
    return None


def detect_schema(df: pd.DataFrame) -> str:
    cols = {str(c).lower(): c for c in df.columns}
    lows = set(cols)
    if any("constituent" in c or "tickers" in c or "members" in c or "components" in c for c in lows) and any("date" in c for c in lows):
        return "constituents_per_date"
    if any("added" in c or "add" == c for c in lows) and any("removed" in c or "delete" in c or "remov" in c for c in lows):
        return "changes_added_removed"
    if "date" in lows and len(df.columns) > 100:
        return "wide_membership_matrix"
    if any("symbol" == c or "ticker" == c for c in lows) and not any("date" in c for c in lows):
        return "current_only"
    return "unknown"


def read_source_tables(path: Path) -> list[pd.DataFrame]:
    try:
        if path.suffix.lower() == ".csv":
            return [pd.read_csv(path)]
        if path.suffix.lower() in {".html", ".htm"}:
            return pd.read_html(path)
        if path.suffix.lower() == ".parquet":
            return [pd.read_parquet(path)]
        if path.suffix.lower() == ".json":
            return [pd.read_json(path)]
    except Exception:
        return []
    return []


def current_tickers() -> set[str]:
    path = DATA_ROOT / "universe" / "sp500_current_constituents.csv"
    if not path.exists():
        return set()
    df = pd.read_csv(path)
    col = "ticker_yfinance" if "ticker_yfinance" in df.columns else ("ticker" if "ticker" in df.columns else df.columns[0])
    return {normalize_ticker(x) for x in df[col].dropna()}


def backtest_dates() -> list[pd.Timestamp]:
    pred = pd.read_parquet(SERIOUS_ROOT / "predictions" / "test" / "champion_test_predictions.parquet", columns=["Date"])
    return sorted(pd.to_datetime(pred["Date"]).dt.tz_localize(None).dropna().unique())


@dataclass
class Context:
    signals: pd.DataFrame
    prices: pd.DataFrame
    open_px: pd.DataFrame
    close_px: pd.DataFrame
    close_spy: pd.Series
    dates: list
    cfg: dict[str, Any]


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


def load_context(cfg: dict[str, Any] | None = None) -> Context:
    cfg = cfg or config()
    signals = pd.read_parquet(SERIOUS_ROOT / "predictions" / "test" / "champion_test_predictions.parquet")
    signals["Date"] = pd.to_datetime(signals["Date"]).dt.tz_localize(None)
    signals["ticker"] = signals["ticker"].map(normalize_ticker)
    cols = ["Date", "ticker", "Open", "Close", "future_return_5d", "close_spy", "close_spy_return_20d", "vix_close", "pct_above_sma200", "volatility_20d"]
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


def universe_sets(universe: pd.DataFrame) -> dict[pd.Timestamp, set[str]]:
    tmp = universe.copy()
    tmp["date"] = pd.to_datetime(tmp["date"]).dt.tz_localize(None)
    tmp["ticker"] = tmp["ticker"].map(normalize_ticker)
    tmp = tmp[tmp["in_universe"].astype(bool)]
    return {pd.Timestamp(d): set(g["ticker"]) for d, g in tmp.groupby("date", sort=True)}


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


def simulate_with_universe(ctx: Context, universe: pd.DataFrame, name: str, source_mode: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    cfg = ctx.cfg
    eligible = universe_sets(universe)
    rb = int(cfg["rebalance_days"])
    dates = ctx.dates[::rb]
    equity = float(cfg["initial_capital"])
    previous_weights: dict[str, float] = {}
    rows = [{"Date": dates[0], "equity": equity, "period_return": 0.0, "gross_return": 0.0, "cost_return": 0.0, "turnover": 0.0, "exposure": 0.0, "spy_period_return": 0.0, "equal_weight_period_return": 0.0, "eligible_ticker_count": len(eligible.get(pd.Timestamp(dates[0]), set()))}]
    trades = []
    positions = []
    for i in range(len(dates) - 2):
        signal_date, entry_date, exit_date = pd.Timestamp(dates[i]), pd.Timestamp(dates[i + 1]), pd.Timestamp(dates[i + 2])
        allowed = eligible.get(signal_date, set())
        day = ctx.signals[ctx.signals["Date"] == signal_date]
        day = day[day["ticker"].isin(allowed)] if allowed else day.iloc[0:0]
        selected = select_low_turnover(day, set(previous_weights), int(cfg["top_n"]), int(cfg["keep_rank"]))
        exposure = exposure_ma100_ma200(day, float(cfg["missing_regime_exposure"])) if not day.empty else 0.0
        weights = {}
        if not selected.empty and exposure > 0:
            w = min(float(cfg["max_position_weight"]), exposure / len(selected))
            weights = {t: w for t in selected["ticker"].tolist()}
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
        net = gross - float(cfg["cost_per_turnover"]) * turnover
        equity *= max(0.0, 1.0 + net)
        rows.append({"Date": exit_date, "equity": equity, "period_return": net, "gross_return": gross, "cost_return": float(cfg["cost_per_turnover"]) * turnover, "turnover": turnover, "exposure": sum(weights.values()), "spy_period_return": spy_ret, "equal_weight_period_return": ew_ret, "eligible_ticker_count": len(allowed)})
        previous_weights = weights
    eq = pd.DataFrame(rows)
    tr = pd.DataFrame(trades)
    pos = pd.DataFrame(positions)
    metrics = metric_from_equity(eq, tr, cfg, name)
    official = official_champion_metrics()
    metrics.update({
        "source_mode": source_mode,
        "official_champion_return": float(official["total_return"]),
        "return_capture_vs_official": float(metrics["total_return"] / official["total_return"]) if official.get("total_return") else math.nan,
        "average_eligible_ticker_count": float(eq["eligible_ticker_count"].iloc[1:].mean()) if len(eq) > 1 else math.nan,
        "min_eligible_ticker_count": int(eq["eligible_ticker_count"].iloc[1:].min()) if len(eq) > 1 else 0,
        "max_eligible_ticker_count": int(eq["eligible_ticker_count"].iloc[1:].max()) if len(eq) > 1 else 0,
        "cost_model_used": cfg["cost_model_used"],
    })
    return eq, tr, pos, metrics


def save_backtest(name: str, eq: pd.DataFrame, tr: pd.DataFrame, pos: pd.DataFrame, metrics: dict[str, Any]) -> None:
    out = PHASE6B_ROOT / "tables" / name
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
        if not df.empty and y in df:
            vals = df[y]
            if y == "equity":
                vals = vals / vals.iloc[0]
            plt.plot(pd.to_datetime(df["Date"]), vals, label=name)
    plt.title(title)
    plt.legend()
    plt.tight_layout()
    plt.savefig(path)
    plt.close()


def compile_new_scripts() -> tuple[bool, str]:
    proc = subprocess.run([sys.executable, "-m", "py_compile", *[str(ROOT / p) for p in NEW_PHASE6B_SCRIPTS]], cwd=ROOT, text=True, capture_output=True)
    return proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


def run_step(script: str) -> tuple[bool, float, str]:
    start = time.time()
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT, text=True, capture_output=True)
    return proc.returncode == 0, time.time() - start, (proc.stdout or "") + (proc.stderr or "")
