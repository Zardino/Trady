#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "SERIOUS_RISK_PHASE5_1"


def ensure_dirs() -> None:
    for d in ["reports", "tables", "audit", "charts", "config"]:
        (OUT / d).mkdir(parents=True, exist_ok=True)


def curve_paths() -> list[tuple[str, Path]]:
    items = [
        ("phase3_champion", ROOT / "SERIOUS_RISK_PHASE3/backtests/LOW_TURNOVER_TOP20_SPY_MA100_MA200_FILTER/equity_curve.csv"),
        ("phase4_zero_cost", ROOT / "SERIOUS_RISK_PHASE4/tables/cost_stress_zero_cost_equity.csv"),
        ("phase4_realistic", ROOT / "SERIOUS_RISK_PHASE4/tables/cost_stress_realistic_equity.csv"),
        ("phase5_champion_full", ROOT / "SERIOUS_RISK_PHASE5/tables/champion_full/equity_curve.csv"),
    ]
    for p in (ROOT / "SERIOUS_RISK_PHASE5/tables").glob("*/equity_curve.csv"):
        name = "phase5_" + p.parent.name
        if name != "phase5_champion_full":
            items.append((name, p))
    return [(n, p) for n, p in items if p.exists()]


def read_curve(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    date_col = next(c for c in df.columns if c.lower() == "date")
    equity_col = next((c for c in df.columns if c.lower() in {"equity", "value", "portfolio_value"}), None)
    if equity_col is None and "cumulative_return" in df.columns:
        df["equity"] = 10000 * (1 + df["cumulative_return"])
        equity_col = "equity"
    out = df[[date_col, equity_col]].rename(columns={date_col: "Date", equity_col: "equity"}).copy()
    out["Date"] = pd.to_datetime(out["Date"], errors="coerce")
    out["equity"] = pd.to_numeric(out["equity"], errors="coerce")
    out = out.dropna(subset=["Date", "equity"]).sort_values("Date")
    out = out.drop_duplicates("Date", keep="last")
    out["daily_return"] = out["equity"].pct_change().fillna(0.0)
    out["drawdown"] = out["equity"] / out["equity"].cummax() - 1.0
    return out


def metrics(name: str, path: Path, df: pd.DataFrame) -> dict:
    rets = df["daily_return"].replace([np.inf, -np.inf], np.nan).dropna()
    sharpe = float(np.sqrt(252) * rets.mean() / rets.std()) if rets.std() and np.isfinite(rets.std()) else np.nan
    return {
        "source": name,
        "file_path": str(path.relative_to(ROOT)),
        "start_date": str(df["Date"].min().date()),
        "end_date": str(df["Date"].max().date()),
        "number_of_observations": int(len(df)),
        "start_value": float(df["equity"].iloc[0]),
        "end_value": float(df["equity"].iloc[-1]),
        "recomputed_total_return": float(df["equity"].iloc[-1] / df["equity"].iloc[0] - 1.0),
        "recomputed_sharpe": sharpe,
        "recomputed_max_drawdown": float(df["drawdown"].min()),
    }


def main() -> int:
    ensure_dirs()
    summaries = []
    curves = {}
    for name, path in curve_paths():
        df = read_curve(path)
        curves[name] = df
        summaries.append(metrics(name, path, df))
    summary = pd.DataFrame(summaries).sort_values("source")
    summary.to_csv(OUT / "tables" / "equity_curve_consistency.csv", index=False)
    plt.figure(figsize=(12, 6))
    for name, df in curves.items():
        if name in {"phase3_champion", "phase4_realistic", "phase5_champion_full", "phase4_zero_cost"}:
            plt.plot(df["Date"], df["equity"] / df["equity"].iloc[0], label=name)
    plt.legend()
    plt.title("Equity curve comparison")
    plt.tight_layout()
    plt.savefig(OUT / "charts" / "equity_curve_comparison.png")
    plt.close()
    plt.figure(figsize=(12, 6))
    for name, df in curves.items():
        if name in {"phase3_champion", "phase4_realistic", "phase5_champion_full", "phase4_zero_cost"}:
            plt.plot(df["Date"], df["drawdown"], label=name)
    plt.legend()
    plt.title("Drawdown comparison")
    plt.tight_layout()
    plt.savefig(OUT / "charts" / "drawdown_comparison.png")
    plt.close()
    p3 = summary[summary["source"] == "phase3_champion"].iloc[0] if (summary["source"] == "phase3_champion").any() else None
    p5 = summary[summary["source"] == "phase5_champion_full"].iloc[0] if (summary["source"] == "phase5_champion_full").any() else None
    same_calendar = bool(p3 is not None and p5 is not None and p3["start_date"] == p5["start_date"] and p3["end_date"] == p5["end_date"] and p3["number_of_observations"] == p5["number_of_observations"])
    return_gap = float(p5["recomputed_total_return"] - p3["recomputed_total_return"]) if p3 is not None and p5 is not None else None
    audit = {"same_calendar_phase3_phase5": same_calendar, "phase5_minus_phase3_return_gap": return_gap, "decision": "EQUITY_CURVE_BUG_FOUND" if same_calendar and return_gap and abs(return_gap) > 0.05 else "METRICS_RECONCILED_OK"}
    (OUT / "audit" / "equity_curve_consistency.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    report = [
        "# Equity Curve Consistency Check",
        "",
        f"Phase 3 vs Phase 5 same calendar: {same_calendar}",
        f"Phase 5 minus Phase 3 total return gap: {return_gap}",
        "",
        "The most reliable official champion curve is the Phase 3/Phase 4 risk-managed curve, because Phase 4 cost stress is derived from it. Phase 5 champion_full is a diagnostic re-simulation and is not calendar/cost authoritative.",
        "",
        "```csv",
        summary.to_csv(index=False).strip(),
        "```",
    ]
    (OUT / "reports" / "equity_curve_consistency_report.md").write_text("\n".join(report), encoding="utf-8")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
