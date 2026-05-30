#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from risk_phase6_utils import ROOT, DATA_ROOT, PHASE6_ROOT, ensure_dirs, log, write_json, write_md


TERMS = [
    "constituent", "membership", "sp500", "s&p", "index_member", "index_members",
    "addition", "removal", "delisted", "old_ticker", "ticker_change", "ticker_changes",
    "historical", "universe",
]
SCHEMA_TERMS = ["start_date", "end_date", "date_added", "date_removed", "added", "removed", "ticker", "symbol", "company", "sector", "cik"]


def inspect_file(path: Path) -> dict:
    rel = str(path.relative_to(ROOT))
    row = {"path": rel, "suffix": path.suffix.lower(), "size_bytes": path.stat().st_size, "readable": False, "columns": [], "matching_columns": [], "usefulness": "unknown"}
    try:
        if path.suffix.lower() == ".csv":
            df = pd.read_csv(path, nrows=25)
            cols = df.columns.tolist()
        elif path.suffix.lower() in {".json"}:
            data = json.loads(path.read_text(encoding="utf-8"))
            cols = list(data[0].keys()) if isinstance(data, list) and data and isinstance(data[0], dict) else (list(data.keys()) if isinstance(data, dict) else [])
        elif path.suffix.lower() == ".parquet":
            import pyarrow.parquet as pq
            cols = pq.ParquetFile(path).schema.names
        else:
            cols = []
        row["readable"] = True
        row["columns"] = cols
        row["matching_columns"] = [c for c in cols if any(t in c.lower() for t in SCHEMA_TERMS)]
    except Exception as exc:
        row["error"] = str(exc)
    cols_l = {str(c).lower() for c in row["columns"]}
    has_start = bool(cols_l & {"start_date", "date_added", "added"})
    has_end = bool(cols_l & {"end_date", "date_removed", "removed"})
    has_ticker = bool(cols_l & {"ticker", "symbol", "ticker_yfinance", "ticker_original"})
    if has_start and has_end and has_ticker:
        row["usefulness"] = "possible_true_point_in_time"
    elif has_ticker and ("sp500" in rel.lower() or "constituent" in rel.lower() or "universe" in rel.lower()):
        row["usefulness"] = "current_or_static_universe"
    elif "delisted" in rel.lower() or "ticker_change" in rel.lower():
        row["usefulness"] = "possible_bias_fix_support"
    else:
        row["usefulness"] = "low"
    return row


def main() -> int:
    ensure_dirs()
    log("START universe source audit", "risk_25_universe_source_audit.log")
    files = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or "__pycache__" in str(path):
            continue
        low = str(path).lower()
        if any(t in low for t in TERMS) and path.suffix.lower() in {".csv", ".json", ".parquet", ".md"}:
            files.append(path)
    rows = [inspect_file(p) for p in files]
    df = pd.DataFrame(rows).sort_values(["usefulness", "path"]) if rows else pd.DataFrame()
    df.to_csv(PHASE6_ROOT / "tables" / "discovered_universe_files.csv", index=False)
    current = DATA_ROOT / "universe" / "sp500_current_constituents.csv"
    true_pit = bool(len(df) and (df["usefulness"] == "possible_true_point_in_time").any())
    audit = {
        "current_universe_found": current.exists(),
        "candidate_files": int(len(df)),
        "true_point_in_time_candidate_found": true_pit,
        "phase6_mode": "TRUE_POINT_IN_TIME_AVAILABLE" if true_pit else "FALLBACK_PROXY_ONLY",
        "can_validate_fully": bool(true_pit),
    }
    write_json(audit, PHASE6_ROOT / "audit" / "universe_source_audit.json")
    report = [
        "# Universe Source Audit",
        "",
        f"Current S&P 500 universe found: {audit['current_universe_found']}",
        f"Candidate files found: {audit['candidate_files']}",
        f"True point-in-time candidate found: {audit['true_point_in_time_candidate_found']}",
        f"Phase 6 mode: **{audit['phase6_mode']}**",
        "",
        "No missing membership data was invented. If no true point-in-time source exists, Phase 6 can only run conservative proxy checks.",
        "",
        "```csv",
        df.to_csv(index=False).strip() if len(df) else "",
        "```",
    ]
    write_md(report, PHASE6_ROOT / "reports" / "universe_source_audit.md")
    log(f"DONE universe source audit mode={audit['phase6_mode']}", "risk_25_universe_source_audit.log")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
