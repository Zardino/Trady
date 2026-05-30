#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from risk_phase6_utils import (
    PHASE6_ROOT,
    config,
    ensure_dirs,
    load_context,
    load_json,
    log,
    official_champion_equity,
    official_champion_metrics,
    save_backtest,
    save_line_chart,
    simulate_with_universe,
    write_json,
    write_md,
)


UNIVERSE_FILES = [
    ("current_universe_proxy", "current_universe_proxy.csv", "proxy_current_survivors"),
    ("availability_based_proxy", "availability_based_proxy.csv", "proxy_availability_only"),
    ("conservative_intersection_proxy", "conservative_intersection_proxy.csv", "proxy_conservative_intersection"),
]


def add_drawdown(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["drawdown"] = out["equity"] / out["equity"].cummax() - 1.0
    return out


def main() -> int:
    ensure_dirs()
    log("START survivorship bias impact test", "risk_27_survivorship_bias_impact_test.log")
    cfg = config()
    ctx = load_context(cfg)
    official = official_champion_metrics()
    official_eq = add_drawdown(official_champion_equity())
    rows = [{
        "universe_name": "CHAMPION_OFFICIAL_BASELINE",
        "universe_type": "official_phase3_phase4_current_survivor_baseline",
        "total_return": float(official["total_return"]),
        "sharpe": float(official["sharpe"]),
        "max_drawdown": float(official["max_drawdown"]),
        "turnover": float(official.get("turnover_average", official.get("turnover", 0.0))),
        "trades": int(official["number_of_trades"]),
        "official_champion_return": float(official["total_return"]),
        "return_capture_vs_official": 1.0,
        "average_eligible_ticker_count": None,
        "min_eligible_ticker_count": None,
        "max_eligible_ticker_count": None,
        "baseline_source": "official_phase3_phase4",
        "cost_model_used": cfg["cost_model_used"],
    }]
    curves = {"CHAMPION_OFFICIAL_BASELINE": official_eq}
    for name, filename, utype in UNIVERSE_FILES:
        path = PHASE6_ROOT / "tables" / filename
        if not path.exists():
            continue
        universe = pd.read_csv(path)
        eq, tr, pos, metrics = simulate_with_universe(ctx, universe, name, utype)
        save_backtest(name, eq, tr, pos, metrics)
        rows.append(metrics)
        curves[name] = add_drawdown(eq)
    summary = pd.DataFrame(rows)
    summary["return_delta_vs_official"] = summary["total_return"] - float(official["total_return"])
    summary["drawdown_delta_vs_official"] = summary["max_drawdown"] - float(official["max_drawdown"])
    summary.to_csv(PHASE6_ROOT / "tables" / "survivorship_impact_summary.csv", index=False)
    save_line_chart(curves, "equity", PHASE6_ROOT / "charts" / "equity_curve_phase6_comparison.png", "Phase 6 equity comparison")
    save_line_chart(curves, "drawdown", PHASE6_ROOT / "charts" / "drawdown_phase6_comparison.png", "Phase 6 drawdown comparison")
    build = load_json(PHASE6_ROOT / "audit" / "point_in_time_universe_build.json") if (PHASE6_ROOT / "audit" / "point_in_time_universe_build.json").exists() else {}
    proxy_rows = summary[summary["universe_name"] != "CHAMPION_OFFICIAL_BASELINE"]
    audit = {
        "true_point_in_time_available": bool(build.get("TRUE_POINT_IN_TIME_AVAILABLE", False)),
        "official_champion_return": float(official["total_return"]),
        "proxy_tests_run": int(len(proxy_rows)),
        "best_proxy_return": float(proxy_rows["total_return"].max()) if len(proxy_rows) else None,
        "worst_proxy_return": float(proxy_rows["total_return"].min()) if len(proxy_rows) else None,
        "minimum_proxy_ticker_count": float(proxy_rows["min_eligible_ticker_count"].min()) if len(proxy_rows) else None,
        "status": "PROXY_ONLY_INCONCLUSIVE" if not build.get("TRUE_POINT_IN_TIME_AVAILABLE", False) else "TRUE_POINT_IN_TIME_TESTED",
    }
    write_json(audit, PHASE6_ROOT / "audit" / "survivorship_impact_audit.json")
    report = [
        "# Survivorship Bias Impact Test",
        "",
        f"True point-in-time available: {audit['true_point_in_time_available']}",
        f"Official champion return: {audit['official_champion_return']:.6f}",
        f"Proxy tests run: {audit['proxy_tests_run']}",
        "",
        "These proxy tests do not replace historical S&P 500 membership. They only show how the backtest behaves under availability/current-universe filters available inside this project.",
        "",
        "```csv",
        summary.to_csv(index=False).strip(),
        "```",
    ]
    write_md(report, PHASE6_ROOT / "reports" / "survivorship_impact_report.md")
    log(f"DONE survivorship impact status={audit['status']}", "risk_27_survivorship_bias_impact_test.log")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
