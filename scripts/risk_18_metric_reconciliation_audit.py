#!/usr/bin/env python3
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "SERIOUS_RISK_PHASE5_1"
PHASES = {"phase3": ROOT / "SERIOUS_RISK_PHASE3", "phase4": ROOT / "SERIOUS_RISK_PHASE4", "phase5": ROOT / "SERIOUS_RISK_PHASE5"}


def ensure_dirs() -> None:
    for d in ["reports", "tables", "audit", "charts", "config", "logs"]:
        (OUT / d).mkdir(parents=True, exist_ok=True)


def read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def normalize_metric(v: Any) -> float | None:
    try:
        if isinstance(v, str):
            v = v.strip().replace("%", "")
            f = float(v)
            return f / 100.0 if abs(f) > 10 else f
        return float(v)
    except Exception:
        return None


def date_span_from_equity(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        df = pd.read_csv(path)
    except Exception:
        return {}
    date_col = next((c for c in df.columns if c.lower() in {"date", "timestamp"}), None)
    if date_col:
        d = pd.to_datetime(df[date_col], errors="coerce").dropna()
        if len(d):
            return {"start_date": str(d.min().date()), "end_date": str(d.max().date()), "number_of_days": int(len(d))}
    return {}


def extract_json_metrics(phase: str, path: Path) -> list[dict[str, Any]]:
    data = read_json(path)
    if not data:
        return []
    records = []
    candidates = [data]
    if "realistic_cost_metrics" in data and isinstance(data["realistic_cost_metrics"], dict):
        candidates.append(data["realistic_cost_metrics"])
    for obj in candidates:
        if not isinstance(obj, dict):
            continue
        keys = set(obj)
        if not keys & {"total_return", "sharpe", "max_drawdown", "turnover", "turnover_average"}:
            continue
        rec = {
            "phase": phase,
            "file_path": str(path.relative_to(ROOT)),
            "strategy_name": obj.get("strategy") or obj.get("variant") or obj.get("scenario") or obj.get("decision", ""),
            "total_return": normalize_metric(obj.get("total_return")),
            "annualized_return": normalize_metric(obj.get("annualized_return") or obj.get("cagr")),
            "cagr": normalize_metric(obj.get("cagr")),
            "sharpe": normalize_metric(obj.get("sharpe")),
            "max_drawdown": normalize_metric(obj.get("max_drawdown")),
            "turnover": normalize_metric(obj.get("turnover") or obj.get("turnover_average")),
            "trades": obj.get("number_of_trades") or obj.get("trade_count"),
            "spy_return": normalize_metric(obj.get("spy_return")),
            "equal_weight_return": normalize_metric(obj.get("equal_weight_universe_return")),
            "source_type": "json",
        }
        eq = path.with_name("equity_curve.csv")
        rec.update(date_span_from_equity(eq))
        records.append(rec)
    return records


def extract_csv_metrics(phase: str, path: Path) -> list[dict[str, Any]]:
    try:
        df = pd.read_csv(path)
    except Exception:
        return []
    metric_cols = {"total_return", "sharpe", "max_drawdown", "turnover", "turnover_average"}
    if not metric_cols & set(df.columns):
        return []
    records = []
    for _, row in df.iterrows():
        name = str(row.get("strategy", row.get("variant", row.get("scenario", path.stem))))
        if "LOW_TURNOVER_TOP20_SPY_MA100_MA200_FILTER" not in name and "champion" not in name.lower() and path.name not in {"cost_stress_metrics.csv", "regime_strategy_summary.csv", "model_vs_regime_ablation.csv", "signal_attribution_metrics.csv"}:
            continue
        records.append({
            "phase": phase,
            "file_path": str(path.relative_to(ROOT)),
            "strategy_name": name,
            "total_return": normalize_metric(row.get("total_return")),
            "annualized_return": normalize_metric(row.get("annualized_return") or row.get("cagr")),
            "cagr": normalize_metric(row.get("cagr")),
            "sharpe": normalize_metric(row.get("sharpe")),
            "max_drawdown": normalize_metric(row.get("max_drawdown")),
            "turnover": normalize_metric(row.get("turnover") or row.get("turnover_average")),
            "trades": row.get("number_of_trades", row.get("trade_count")),
            "spy_return": normalize_metric(row.get("spy_return")),
            "equal_weight_return": normalize_metric(row.get("equal_weight_universe_return")),
            "source_type": "csv",
        })
    return records


def markdown_mentions(phase: str, path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    records = []
    for pct in re.findall(r"(?<!\d)(185\.2|232\.2|1\.852|2\.322|185\.17|232\.24)\s*%?", text):
        records.append({"phase": phase, "file_path": str(path.relative_to(ROOT)), "strategy_name": "markdown_mention", "total_return": normalize_metric(pct), "source_type": "markdown"})
    return records


def main() -> int:
    ensure_dirs()
    rows: list[dict[str, Any]] = []
    for phase, root in PHASES.items():
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() == ".json":
                rows.extend(extract_json_metrics(phase, path))
            elif path.suffix.lower() == ".csv":
                rows.extend(extract_csv_metrics(phase, path))
            elif path.suffix.lower() == ".md":
                rows.extend(markdown_mentions(phase, path))
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(["phase", "file_path", "strategy_name"])
    df.to_csv(OUT / "tables" / "champion_metric_sources.csv", index=False)
    near185 = df[df["total_return"].between(1.80, 1.90, inclusive="both")] if not df.empty and "total_return" in df else pd.DataFrame()
    near232 = df[df["total_return"].between(2.25, 2.40, inclusive="both")] if not df.empty and "total_return" in df else pd.DataFrame()
    audit = {
        "metric_sources": int(len(df)),
        "sources_near_185pct": int(len(near185)),
        "sources_near_232pct": int(len(near232)),
        "likely_mismatch": "Phase 5 re-simulated champion with a different implementation/selection path" if len(near185) and len(near232) else "insufficient_sources",
    }
    (OUT / "audit" / "metric_reconciliation_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    report = [
        "# Metric Reconciliation Audit",
        "",
        f"Metric sources found: {len(df)}",
        f"Sources near 185.2%: {len(near185)}",
        f"Sources near 232.2%: {len(near232)}",
        "",
        "## Sources near 185.2%",
        "```csv",
        near185.to_csv(index=False).strip(),
        "```",
        "",
        "## Sources near 232.2%",
        "```csv",
        near232.to_csv(index=False).strip(),
        "```",
        "",
        "Preliminary explanation: Phase 3/4 use the Phase 3 risk-managed backtest equity. Phase 5 created diagnostic re-simulations in its own utility and produced a different champion equity curve.",
    ]
    (OUT / "reports" / "metric_reconciliation_audit.md").write_text("\n".join(report), encoding="utf-8")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
