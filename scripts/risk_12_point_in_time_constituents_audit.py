#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from risk_phase5_utils import ROOT, DATA_ROOT, PHASE5_ROOT, ensure_phase5_dirs, log_event, write_json


def inspect_csv(path: Path) -> dict:
    try:
        df = pd.read_csv(path, nrows=20)
        cols = df.columns.tolist()
    except Exception as exc:
        cols = []
        return {"path": str(path.relative_to(ROOT)), "readable": False, "error": str(exc), "columns": []}
    terms = ["start_date", "end_date", "added", "removed", "date_added", "date_removed", "symbol", "ticker", "cik", "company", "sector"]
    return {"path": str(path.relative_to(ROOT)), "readable": True, "columns": cols, "matching_columns": [c for c in cols if any(t in c.lower() for t in terms)]}


def main() -> int:
    ensure_phase5_dirs()
    log_event("START point-in-time constituents audit", "risk_12_point_in_time_constituents_audit.log")
    patterns = ["constituent", "membership", "sp500", "delisted", "ticker_change", "ticker_changes", "historical"]
    files = [p for p in ROOT.rglob("*") if p.is_file() and any(x in str(p).lower() for x in patterns) and "__pycache__" not in str(p)]
    rows = []
    for p in files:
        if p.suffix.lower() == ".csv":
            rows.append(inspect_csv(p))
        else:
            rows.append({"path": str(p.relative_to(ROOT)), "readable": None, "columns": [], "matching_columns": []})
    df = pd.DataFrame(rows)
    df.to_csv(PHASE5_ROOT / "tables" / "constituents_candidate_files.csv", index=False)
    historical = df[df["path"].astype(str).str.contains("historical|membership|delisted|ticker_change", case=False, regex=True)] if len(df) else pd.DataFrame()
    current = DATA_ROOT / "universe" / "sp500_current_constituents.csv"
    has_pit = False
    if len(historical):
        for _, row in historical.iterrows():
            cols = [str(c).lower() for c in row.get("columns", [])] if isinstance(row.get("columns"), list) else []
            if "start_date" in cols and "end_date" in cols and ("ticker" in cols or "symbol" in cols):
                has_pit = True
    audit = {
        "current_constituents_found": current.exists(),
        "point_in_time_membership_found": bool(has_pit),
        "point_in_time_available": bool(has_pit),
        "candidate_files_count": int(len(df)),
        "status": "FOUND_POINT_IN_TIME" if has_pit else "MISSING_POINT_IN_TIME",
        "survivorship_bias_risk": "LOW" if has_pit else "HIGH",
    }
    write_json(audit, PHASE5_ROOT / "audit" / "point_in_time_constituents_audit.json")
    schema = """# S&P 500 Point-In-Time Constituents Schema

Required file: `sp500_historical_constituents.csv`

Minimum columns:
- `ticker`
- `company_name`
- `start_date`
- `end_date`
- `sector`
- `source`
- `notes`

Rules:
- `start_date` is the first date where the ticker is investable inside the S&P 500 universe.
- `end_date` is the index exit date, or empty if still active.
- Each backtest date must use only rows where `start_date <= date` and (`end_date` is empty or `end_date >= date`).
- Tickers added later cannot be selected before their entry date.
- Tickers removed cannot be selected after exit except through explicit delisting/acquisition handling.
- Delisted tickers must be included while they were investable.
- Ticker changes, mergers, acquisitions, and IPO timing must be mapped point-in-time.
"""
    (PHASE5_ROOT / "data_requirements" / "sp500_point_in_time_schema.md").write_text(schema, encoding="utf-8")
    report = [
        "# Point-In-Time Constituents Audit",
        "",
        f"Status: {audit['status']}",
        f"Current constituents found: {audit['current_constituents_found']}",
        f"Point-in-time membership found: {audit['point_in_time_membership_found']}",
        f"Survivorship bias risk: {audit['survivorship_bias_risk']}",
        "",
        "## Candidate Files",
        "```csv",
        df.to_csv(index=False).strip(),
        "```",
        "",
        "No data was invented. If point-in-time membership is missing, survivorship bias remains structurally unresolved.",
    ]
    (PHASE5_ROOT / "reports" / "point_in_time_constituents_audit.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE point-in-time audit status={audit['status']}", "risk_12_point_in_time_constituents_audit.log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
