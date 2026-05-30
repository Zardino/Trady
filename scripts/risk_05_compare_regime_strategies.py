#!/usr/bin/env python3
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RISK3_ROOT = ROOT / "SERIOUS_RISK_PHASE3"
RISK2_ROOT = ROOT / "SERIOUS_RISK_MANAGED"


def log(message: str) -> None:
    line = f"{datetime.now(timezone.utc).replace(microsecond=0).isoformat()} {message}"
    path = RISK3_ROOT / "logs" / "risk_05_compare_regime_strategies.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line, flush=True)


def main() -> int:
    log("START phase3 comparison")
    new = pd.read_csv(RISK3_ROOT / "reports" / "regime_strategy_summary_new_only.csv")
    new["family"] = "phase3_regime"
    old_path = RISK2_ROOT / "reports" / "risk_strategy_summary.csv"
    frames = [new]
    if old_path.exists():
        old = pd.read_csv(old_path)
        frames.append(old)
    common = sorted(set().union(*(set(f.columns) for f in frames)))
    summary = pd.concat([f.reindex(columns=common) for f in frames], ignore_index=True)
    summary["beats_spy"] = summary["total_return"] > summary.get("spy_return", summary.get("spy_buy_hold_return"))
    if "spy_buy_hold_return" in summary:
        summary["spy_compare_return"] = summary["spy_return"].fillna(summary["spy_buy_hold_return"]) if "spy_return" in summary else summary["spy_buy_hold_return"]
    else:
        summary["spy_compare_return"] = summary["spy_return"]
    summary["beats_spy"] = summary["total_return"] > summary["spy_compare_return"]
    summary["beats_equal_weight"] = summary["total_return"] > summary["equal_weight_universe_return"]
    summary["drawdown_ok_25"] = summary["max_drawdown"] >= -0.25
    summary["equal_weight_capture_ok"] = summary["equal_weight_capture_ratio"].fillna(summary["total_return"] / summary["equal_weight_universe_return"]) >= 0.70
    summary["phase3_score"] = (
        summary["sharpe"].fillna(-9) * 2.0
        + summary["total_return"].fillna(0.0)
        + summary["max_drawdown"].fillna(-1.0).clip(lower=-1.0)
        + summary["drawdown_ok_25"].astype(int) * 0.75
        + summary["beats_spy"].astype(int) * 0.50
        + summary["equal_weight_capture_ok"].astype(int) * 0.50
        - summary["turnover_average"].fillna(1.0) * 0.25
    )
    summary = summary.sort_values("phase3_score", ascending=False)
    summary.to_csv(RISK3_ROOT / "reports" / "regime_strategy_summary.csv", index=False)
    phase3 = summary[summary["family"] == "phase3_regime"].copy()
    champion = phase3.sort_values("phase3_score", ascending=False).iloc[0]
    (RISK3_ROOT / "reports" / "regime_champion.json").write_text(json.dumps(champion.to_dict(), indent=2, default=str), encoding="utf-8")
    report = [
        "# Phase 3 Regime Strategy Comparison",
        "",
        f"Champion phase3: {champion['strategy']}",
        f"Return: {champion['total_return']:.4f}",
        f"Sharpe: {champion['sharpe']:.4f}",
        f"Max drawdown: {champion['max_drawdown']:.4f}",
        f"SPY comparison return: {champion['spy_compare_return']:.4f}",
        f"Equal-weight return: {champion['equal_weight_universe_return']:.4f}",
        "",
        "## Full Ranking",
        "```csv",
        summary.to_csv(index=False).strip(),
        "```",
    ]
    (RISK3_ROOT / "reports" / "regime_strategy_report.md").write_text("\n".join(report), encoding="utf-8")
    log(f"DONE champion={champion['strategy']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

