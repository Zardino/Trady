#!/usr/bin/env python3
from __future__ import annotations

import pandas as pd

from risk_phase4_utils import PHASE4_ROOT, config, ensure_phase4_dirs, log_event, metrics_from_equity, read_inputs, save_chart, subset_equity_metrics


def conditional_metrics(eq: pd.DataFrame, trades: pd.DataFrame, cfg: dict, mask: pd.Series, name: str) -> dict:
    sub = eq.loc[mask].copy()
    if len(sub) < 3:
        return {"regime": name, "rows": len(sub), "critical_nan_count": 1}
    sub = sub.reset_index(drop=True)
    sub["equity"] = float(sub["equity"].iloc[0]) * (1.0 + sub["period_return"].fillna(0.0)).cumprod()
    metrics = metrics_from_equity(sub, trades.head(0), cfg, name)
    metrics["regime"] = name
    metrics["rows"] = len(sub)
    return metrics


def main() -> int:
    ensure_phase4_dirs()
    log_event("START walk-forward robustness", "risk_08_walkforward_robustness.log")
    cfg = config()
    _, eq, trades, _, _ = read_inputs(cfg)
    eq["Date"] = pd.to_datetime(eq["Date"])
    trades["entry_date"] = pd.to_datetime(trades["entry_date"])

    windows: list[tuple[str, str, str]] = []
    for year in [2022, 2023, 2024]:
        windows.append((f"{year}", f"{year}-01-01", f"{year}-12-31"))
        windows.append((f"H1 {year}", f"{year}-01-01", f"{year}-06-30"))
        windows.append((f"H2 {year}", f"{year}-07-01", f"{year}-12-31"))
    start_month = eq["Date"].min().to_period("M").to_timestamp()
    end_month = eq["Date"].max().to_period("M").to_timestamp()
    month_starts = pd.date_range(start_month, end_month, freq="MS")
    for start in month_starts:
        end6 = start + pd.DateOffset(months=6) - pd.Timedelta(days=1)
        end12 = start + pd.DateOffset(months=12) - pd.Timedelta(days=1)
        if end6 <= eq["Date"].max():
            windows.append((f"rolling_6m_{start:%Y-%m}", str(start.date()), str(end6.date())))
        if end12 <= eq["Date"].max():
            windows.append((f"rolling_12m_{start:%Y-%m}", str(start.date()), str(end12.date())))

    rows = [subset_equity_metrics(eq, trades, cfg, s, e, name) for name, s, e in windows]
    wf = pd.DataFrame(rows)
    wf.to_csv(PHASE4_ROOT / "tables" / "walkforward_metrics.csv", index=False)

    masks = {
        "spy_above_ma200": eq["spy_close"] > eq["spy_sma200"],
        "spy_below_ma200": eq["spy_close"] <= eq["spy_sma200"],
        "spy_above_ma100_and_ma200": (eq["spy_close"] > eq["spy_sma100"]) & (eq["spy_close"] > eq["spy_sma200"]),
        "spy_below_ma100_or_ma200": (eq["spy_close"] <= eq["spy_sma100"]) | (eq["spy_close"] <= eq["spy_sma200"]),
    }
    tmp = eq.copy()
    tmp["month"] = tmp["Date"].dt.to_period("M")
    month_spy = tmp.groupby("month")["spy_period_return"].apply(lambda s: (1.0 + s.fillna(0.0)).prod() - 1.0)
    positive_months = set(month_spy[month_spy > 0].index)
    masks["spy_positive_months"] = tmp["month"].isin(positive_months)
    masks["spy_negative_months"] = ~tmp["month"].isin(positive_months)
    regime_rows = [conditional_metrics(eq, trades, cfg, mask.fillna(False), name) for name, mask in masks.items()]
    regime = pd.DataFrame(regime_rows)
    regime.to_csv(PHASE4_ROOT / "tables" / "regime_robustness_metrics.csv", index=False)

    chart_eq = eq.copy()
    chart_eq["drawdown"] = chart_eq["equity"] / chart_eq["equity"].cummax() - 1.0
    chart_eq["strategy_return"] = chart_eq["equity"] / chart_eq["equity"].iloc[0] - 1.0
    chart_eq["spy_return"] = (1.0 + chart_eq["spy_period_return"].fillna(0.0)).cumprod() - 1.0
    chart_eq["equal_weight_return"] = (1.0 + chart_eq["equal_weight_period_return"].fillna(0.0)).cumprod() - 1.0
    save_chart(chart_eq, "Date", ["strategy_return", "spy_return", "equal_weight_return"], PHASE4_ROOT / "charts" / "walkforward_returns.png", "Walk-forward cumulative returns")
    save_chart(chart_eq, "Date", ["drawdown"], PHASE4_ROOT / "charts" / "walkforward_drawdowns.png", "Champion drawdown")

    annual = wf[wf["window"].astype(str).isin(["2022", "2023", "2024"])]
    weak_years = annual[annual["total_return"] <= 0]["window"].tolist() if "total_return" in annual else []
    status = "WARNING" if weak_years else "PASS"
    report = [
        "# Walk-Forward Robustness",
        "",
        f"Status: {status}",
        f"Weak years: {weak_years}",
        "",
        "## Window Metrics",
        "```csv",
        wf.to_csv(index=False).strip(),
        "```",
        "",
        "## Regime Metrics",
        "```csv",
        regime.to_csv(index=False).strip(),
        "```",
    ]
    (PHASE4_ROOT / "reports" / "walkforward_robustness_report.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE walk-forward robustness status={status}", "risk_08_walkforward_robustness.log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

