#!/usr/bin/env python3
from __future__ import annotations

import json
import re

import pandas as pd

from risk_phase6b_utils import PHASE6B_ROOT, backtest_dates, current_tickers, detect_schema, ensure_dirs, find_date_col, log, normalize_ticker, read_source_tables, split_tickers, write_json, write_md


def explode_constituents(df: pd.DataFrame, source_id: str) -> pd.DataFrame:
    date_col = find_date_col(df)
    member_col = next((c for c in df.columns if any(x in str(c).lower() for x in ["constituent", "ticker", "member", "component", "symbols"])), None)
    if not date_col or not member_col:
        return pd.DataFrame()
    rows = []
    for _, r in df.iterrows():
        d = pd.to_datetime(r[date_col], errors="coerce")
        if pd.isna(d):
            continue
        for t in split_tickers(r[member_col]):
            rows.append({"source_id": source_id, "date": d, "ticker": t, "in_universe": True, "source_confidence": "medium", "source_schema": "constituents_per_date", "notes": "Exploded constituent list."})
    return pd.DataFrame(rows)


def melt_wide(df: pd.DataFrame, source_id: str) -> pd.DataFrame:
    date_col = find_date_col(df)
    if not date_col:
        return pd.DataFrame()
    rows = []
    tick_cols = [c for c in df.columns if c != date_col]
    for _, r in df.iterrows():
        d = pd.to_datetime(r[date_col], errors="coerce")
        if pd.isna(d):
            continue
        for c in tick_cols:
            val = r[c]
            in_uni = bool(pd.notna(val) and str(val).strip() not in {"0", "False", "false", ""})
            if in_uni:
                rows.append({"source_id": source_id, "date": d, "ticker": normalize_ticker(c), "in_universe": True, "source_confidence": "medium", "source_schema": "wide_membership_matrix", "notes": "Wide membership matrix."})
    return pd.DataFrame(rows)


def reconstruct_from_changes(df: pd.DataFrame, source_id: str) -> pd.DataFrame:
    date_col = find_date_col(df)
    added_col = next((c for c in df.columns if "add" in str(c).lower()), None)
    removed_col = next((c for c in df.columns if "remov" in str(c).lower() or "delete" in str(c).lower()), None)
    if not date_col or not added_col or not removed_col:
        return pd.DataFrame()
    changes = df[[date_col, added_col, removed_col]].copy()
    changes["date"] = pd.to_datetime(changes[date_col], errors="coerce")
    changes = changes.dropna(subset=["date"]).sort_values("date", ascending=False)
    dates = [pd.Timestamp(d) for d in backtest_dates()]
    current = current_tickers()
    rows = []
    membership = set(current)
    # Walk backward from current membership through known changes.
    change_rows = list(changes.to_dict("records"))
    idx = 0
    for d in sorted(dates, reverse=True):
        while idx < len(change_rows) and pd.Timestamp(change_rows[idx]["date"]) > d:
            for t in split_tickers(change_rows[idx][added_col]):
                membership.discard(t)
            for t in split_tickers(change_rows[idx][removed_col]):
                membership.add(t)
            idx += 1
        for t in sorted(membership):
            rows.append({"source_id": source_id, "date": d, "ticker": t, "in_universe": True, "source_confidence": "low_medium", "source_schema": "changes_reconstructed_from_current", "notes": "Reconstructed backwards from current list and additions/removals; depends on completeness of changes table."})
    return pd.DataFrame(rows)


def normalize_source(row: pd.Series) -> pd.DataFrame:
    path = row.get("file_path")
    source_id = row["source_id"]
    frames = read_source_tables(pd.Path(path) if hasattr(pd, "Path") else __import__("pathlib").Path(path))
    outs = []
    for df in frames:
        schema = detect_schema(df)
        if schema == "constituents_per_date":
            outs.append(explode_constituents(df, source_id))
        elif schema == "wide_membership_matrix":
            outs.append(melt_wide(df, source_id))
        elif schema == "changes_added_removed":
            outs.append(reconstruct_from_changes(df, source_id))
        elif schema == "current_only":
            continue
    return pd.concat([x for x in outs if not x.empty], ignore_index=True) if outs else pd.DataFrame()


def main() -> int:
    ensure_dirs()
    log("START free PIT source normalizer", "risk_30_free_pit_source_normalizer.log")
    inv_path = PHASE6B_ROOT / "tables" / "free_sources_inventory.csv"
    inv = pd.read_csv(inv_path) if inv_path.exists() else pd.DataFrame()
    frames = []
    summary = []
    for _, row in inv[inv.get("usable_candidate", False).astype(bool)].iterrows() if len(inv) else []:
        try:
            norm = normalize_source(row)
            usable = not norm.empty
            if usable:
                frames.append(norm)
            summary.append({"source_id": row["source_id"], "schema_detected": row.get("schema_detected"), "normalized_rows": int(len(norm)), "ticker_count": int(norm["ticker"].nunique()) if usable else 0, "date_min": str(pd.to_datetime(norm["date"]).min().date()) if usable else None, "date_max": str(pd.to_datetime(norm["date"]).max().date()) if usable else None, "usable_normalized": usable})
        except Exception as exc:
            summary.append({"source_id": row["source_id"], "schema_detected": row.get("schema_detected"), "normalized_rows": 0, "ticker_count": 0, "date_min": None, "date_max": None, "usable_normalized": False, "warning": str(exc)})
    long = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["source_id", "date", "ticker", "in_universe", "source_confidence", "source_schema", "notes"])
    if not long.empty:
        long["date"] = pd.to_datetime(long["date"]).dt.tz_localize(None)
        long["ticker"] = long["ticker"].map(normalize_ticker)
        long = long.drop_duplicates(["source_id", "date", "ticker"])
    long.to_csv(PHASE6B_ROOT / "tables" / "normalized_membership_long.csv", index=False)
    summ = pd.DataFrame(summary)
    summ.to_csv(PHASE6B_ROOT / "tables" / "normalized_source_summary.csv", index=False)
    audit = {"normalized_sources": int(summ["usable_normalized"].sum()) if len(summ) else 0, "normalized_rows": int(len(long)), "source_ids": sorted(long["source_id"].unique().tolist()) if len(long) else []}
    write_json(audit, PHASE6B_ROOT / "audit" / "free_source_normalization_audit.json")
    report = ["# Free PIT Source Normalization", "", f"Normalized sources: {audit['normalized_sources']}", f"Rows: {audit['normalized_rows']}", "", "```csv", summ.to_csv(index=False).strip(), "```"]
    write_md(report, PHASE6B_ROOT / "reports" / "free_source_normalization_report.md")
    log(f"DONE normalizer sources={audit['normalized_sources']} rows={audit['normalized_rows']}", "risk_30_free_pit_source_normalizer.log")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
