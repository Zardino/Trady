#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from risk_phase4_utils import DATA_ROOT, PHASE4_ROOT, ROOT, ensure_phase4_dirs, log_event, write_json


def main() -> int:
    ensure_phase4_dirs()
    log_event("START survivorship bias report", "risk_10_survivorship_bias_report.log")
    patterns = ["historical", "constituent", "membership", "delisted", "sp500", "survivorship"]
    files = []
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        s = str(p).lower()
        if any(tok in s for tok in patterns):
            files.append(str(p.relative_to(ROOT)))
    current = DATA_ROOT / "universe" / "sp500_current_constituents.csv"
    historical_candidates = [f for f in files if any(tok in f.lower() for tok in ["historical", "membership", "delisted"]) and "pycache" not in f.lower()]
    has_historical = bool(historical_candidates)
    risk = "LOW" if has_historical else "HIGH"
    findings = []
    findings.append({"item": "current_constituents_file", "status": "FOUND" if current.exists() else "MISSING", "path": str(current), "severity": "info"})
    findings.append({"item": "historical_membership", "status": "FOUND" if has_historical else "MISSING", "path": ";".join(historical_candidates[:20]), "severity": "info" if has_historical else "high"})
    findings.append({"item": "delisted_tickers", "status": "FOUND" if any("delisted" in f.lower() for f in files) else "MISSING", "path": "", "severity": "high"})
    df = pd.DataFrame(findings)
    df.to_csv(PHASE4_ROOT / "tables" / "survivorship_bias_findings.csv", index=False)
    audit = {"risk": risk, "files_scanned_count": len(files), "matching_files": files[:500], "has_historical_membership": has_historical, "findings": findings}
    write_json(audit, PHASE4_ROOT / "audit" / "survivorship_bias_audit.json")
    plan = [
        "Use point-in-time S&P 500 historical constituents.",
        "Include delisted tickers and delisting returns where available.",
        "Map ticker changes through time.",
        "Handle mergers/acquisitions and cash/stock exits.",
        "Respect IPO and index-entry dates; no ticker should appear before it was investable.",
        "Build equal-weight benchmark from point-in-time membership.",
    ]
    report = [
        "# Survivorship Bias Report",
        "",
        f"Risk: {risk}",
        "",
        "The current project appears to use current S&P 500 constituents unless a historical membership file is listed below.",
        "",
        "## Findings",
        "```csv",
        df.to_csv(index=False).strip(),
        "```",
        "",
        "## Technical Correction Plan",
        "\n".join(f"- {x}" for x in plan),
    ]
    (PHASE4_ROOT / "reports" / "survivorship_bias_report.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE survivorship bias report risk={risk}", "risk_10_survivorship_bias_report.log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

