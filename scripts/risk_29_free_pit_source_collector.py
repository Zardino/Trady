#!/usr/bin/env python3
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pandas as pd

from risk_phase6b_utils import PHASE6B_ROOT, ROOT, config, ensure_dirs, inspect_table, log, safe_download, write_json, write_md


LOCAL_TERMS = ["sp500", "constituent", "historical", "membership", "addition", "removal", "delisted", "index_member", "universe", "ticker_history"]


def local_candidates() -> list[Path]:
    out = []
    for p in ROOT.rglob("*"):
        if not p.is_file() or "SERIOUS_RISK_PHASE6B_FREE_PIT" in str(p) or "__pycache__" in str(p):
            continue
        if any(part.startswith("SERIOUS_RISK_PHASE") for part in p.parts) or "SERIOUS_RISK_MANAGED" in p.parts:
            continue
        if p.suffix.lower() not in {".csv", ".parquet", ".json", ".xlsx", ".txt"}:
            continue
        low = str(p).lower()
        if any(t in low for t in LOCAL_TERMS):
            out.append(p)
    return out


def main() -> int:
    ensure_dirs()
    log("START free PIT source collector", "risk_29_free_pit_source_collector.log")
    cfg = config()
    rows = []
    for src in cfg["sources"]:
        sid = src["source_id"]
        ext = ".html" if src["source_type"] == "wikipedia_html" else ".csv"
        dest = PHASE6B_ROOT / "raw_sources" / f"{sid}{ext}"
        ok, err = safe_download(src["url"], dest)
        if not ok and dest.exists() and dest.stat().st_size > 0:
            ok = True
            err = f"download_failed_used_cache: {err}"
        meta = inspect_table(dest) if ok and dest.exists() else {}
        rows.append({
            "source_id": sid,
            "source_type": src["source_type"],
            "url_or_path": src["url"],
            "retrieved_at": pd.Timestamp.utcnow().isoformat(),
            "file_path": str(dest),
            "file_size": dest.stat().st_size if dest.exists() else 0,
            "schema_detected": meta.get("schema_detected", "unavailable"),
            "rows": meta.get("rows", 0),
            "date_min": meta.get("date_min"),
            "date_max": meta.get("date_max"),
            "ticker_count": meta.get("ticker_count"),
            "usable_candidate": bool(ok and meta.get("rows", 0) > 0),
            "warnings": err,
        })
    for i, path in enumerate(local_candidates(), start=1):
        dest = PHASE6B_ROOT / "raw_sources" / f"local_{i}_{path.name}"
        try:
            shutil.copy2(path, dest)
            ok, err = True, ""
        except Exception as exc:
            ok, err = False, str(exc)
        meta = inspect_table(dest) if ok and dest.exists() else {}
        rows.append({
            "source_id": f"local_{i}_{path.stem}",
            "source_type": "local_file",
            "url_or_path": str(path),
            "retrieved_at": pd.Timestamp.utcnow().isoformat(),
            "file_path": str(dest),
            "file_size": dest.stat().st_size if dest.exists() else 0,
            "schema_detected": meta.get("schema_detected", "unavailable"),
            "rows": meta.get("rows", 0),
            "date_min": meta.get("date_min"),
            "date_max": meta.get("date_max"),
            "ticker_count": meta.get("ticker_count"),
            "usable_candidate": bool(ok and meta.get("rows", 0) > 0),
            "warnings": err,
        })
    inv = pd.DataFrame(rows)
    inv.to_csv(PHASE6B_ROOT / "tables" / "free_sources_inventory.csv", index=False)
    audit = {
        "sources_attempted": int(len(rows)),
        "usable_candidates": int(inv["usable_candidate"].sum()) if len(inv) else 0,
        "downloaded_sources": int(((inv["file_size"] > 0) & inv["source_type"].astype(str).str.contains("github|wikipedia")).sum()) if len(inv) else 0,
        "network_warnings": inv[inv["warnings"].astype(str).str.len() > 0][["source_id", "warnings"]].to_dict("records") if len(inv) else [],
    }
    write_json(audit, PHASE6B_ROOT / "audit" / "free_source_collection_audit.json")
    report = ["# Free PIT Source Collection", "", f"Sources attempted: {audit['sources_attempted']}", f"Usable candidates: {audit['usable_candidates']}", "", "```csv", inv.to_csv(index=False).strip(), "```"]
    write_md(report, PHASE6B_ROOT / "reports" / "free_source_collection_report.md")
    log(f"DONE collector usable={audit['usable_candidates']}", "risk_29_free_pit_source_collector.log")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
