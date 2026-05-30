#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from risk_phase6b_utils import (
    PHASE6B_ROOT,
    config,
    ensure_dirs,
    load_context,
    log,
    official_champion_equity,
    official_champion_metrics,
    save_backtest,
    save_line_chart,
    simulate_with_universe,
    write_json,
    write_md,
)


def add_drawdown(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["drawdown"] = out["equity"] / out["equity"].cummax() - 1.0
    return out


def main() -> int:
    ensure_dirs()
    log("START rerun Phase 6 with free PIT", "risk_33_rerun_phase6_with_free_pit.log")
    cfg = config()
    ctx = load_context(cfg)
    official = official_champion_metrics()
    official_eq = add_drawdown(official_champion_equity())
    rows = [{
        "universe_name": "CHAMPION_OFFICIAL",
        "source_mode": "official_phase3_phase4",
        "total_return": float(official["total_return"]),
        "sharpe": float(official["sharpe"]),
        "max_drawdown": float(official["max_drawdown"]),
        "turnover": float(official.get("turnover_average", official.get("turnover", 0.0))),
        "trades": int(official["number_of_trades"]),
        "return_capture_vs_official": 1.0,
        "average_eligible_ticker_count": None,
        "min_eligible_ticker_count": None,
        "cost_model_used": cfg["cost_model_used"],
    }]
    curves = {"CHAMPION_OFFICIAL": official_eq}
    universe_path = PHASE6B_ROOT / "tables" / "free_point_in_time_universe.csv"
    if universe_path.exists():
        universe = pd.read_csv(universe_path)
        build = json.loads((PHASE6B_ROOT / "audit" / "free_pit_universe_build_audit.json").read_text(encoding="utf-8"))
        eq, tr, pos, metrics = simulate_with_universe(ctx, universe, "FREE_PIT_UNIVERSE", build.get("source_mode", "unknown"))
        save_backtest("FREE_PIT_UNIVERSE", eq, tr, pos, metrics)
        rows.append(metrics)
        curves["FREE_PIT_UNIVERSE"] = add_drawdown(eq)
    summary = pd.DataFrame(rows)
    summary["return_delta_vs_champion"] = summary["total_return"] - float(official["total_return"])
    summary["drawdown_delta_vs_champion"] = summary["max_drawdown"] - float(official["max_drawdown"])
    summary.to_csv(PHASE6B_ROOT / "tables" / "free_pit_survivorship_impact_summary.csv", index=False)
    save_line_chart(curves, "equity", PHASE6B_ROOT / "charts" / "equity_curve_free_pit_comparison.png", "Free PIT equity comparison")
    save_line_chart(curves, "drawdown", PHASE6B_ROOT / "charts" / "drawdown_free_pit_comparison.png", "Free PIT drawdown comparison")
    counts = pd.read_csv(PHASE6B_ROOT / "tables" / "free_pit_universe_daily_counts.csv") if (PHASE6B_ROOT / "tables" / "free_pit_universe_daily_counts.csv").exists() else pd.DataFrame()
    if not counts.empty:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.figure(figsize=(12, 5))
        plt.plot(pd.to_datetime(counts["date"]), counts["ticker_count"])
        plt.title("Free PIT constituent count")
        plt.tight_layout()
        plt.savefig(PHASE6B_ROOT / "charts" / "free_pit_constituent_count.png")
        plt.close()
    free = summary[summary["universe_name"] == "FREE_PIT_UNIVERSE"]
    audit = {
        "official_champion_return": float(official["total_return"]),
        "free_pit_return": float(free["total_return"].iloc[0]) if len(free) else None,
        "return_delta": float(free["return_delta_vs_champion"].iloc[0]) if len(free) else None,
        "free_pit_drawdown": float(free["max_drawdown"].iloc[0]) if len(free) else None,
        "average_ticker_count": float(free["average_eligible_ticker_count"].iloc[0]) if len(free) else None,
        "impact_status": "FREE_PIT_BACKTEST_DONE" if len(free) else "NO_FREE_PIT_UNIVERSE",
    }
    write_json(audit, PHASE6B_ROOT / "audit" / "free_pit_survivorship_impact_audit.json")
    report = ["# Free PIT Survivorship Impact", "", f"Official champion return: {audit['official_champion_return']}", f"Free PIT return: {audit['free_pit_return']}", f"Return delta: {audit['return_delta']}", "", "```csv", summary.to_csv(index=False).strip(), "```"]
    write_md(report, PHASE6B_ROOT / "reports" / "free_pit_survivorship_impact_report.md")
    log(f"DONE free PIT impact status={audit['impact_status']}", "risk_33_rerun_phase6_with_free_pit.log")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
