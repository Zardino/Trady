#!/usr/bin/env python3
from __future__ import annotations

import json
import math
from collections import Counter

import pandas as pd

from risk_phase6b_utils import PHASE6B_ROOT, backtest_dates, config, current_tickers, ensure_dirs, log, write_json, write_md
from risk_31_free_pit_cross_source_audit import daily_sets


def best_single_source(long: pd.DataFrame, dates: list[pd.Timestamp]) -> tuple[str | None, dict[pd.Timestamp, set[str]]]:
    best_sid = None
    best_sets: dict[pd.Timestamp, set[str]] = {}
    best_score = (-1.0, -1.0)
    for sid in sorted(long["source_id"].unique()):
        ds = daily_sets(long, sid, dates)
        coverage = len(ds) / max(len(dates), 1)
        avg_count = sum(len(v) for v in ds.values()) / max(len(ds), 1)
        score = (coverage, -abs(avg_count - 503))
        if score > best_score:
            best_score = score
            best_sid = sid
            best_sets = ds
    return best_sid, best_sets


def main() -> int:
    ensure_dirs()
    log("START build free PIT universe", "risk_32_build_free_point_in_time_universe.log")
    cfg = config()
    dates = [pd.Timestamp(d) for d in backtest_dates()]
    long_path = PHASE6B_ROOT / "tables" / "normalized_membership_long.csv"
    long = pd.read_csv(long_path) if long_path.exists() else pd.DataFrame()
    cross = json.loads((PHASE6B_ROOT / "audit" / "cross_source_audit.json").read_text(encoding="utf-8")) if (PHASE6B_ROOT / "audit" / "cross_source_audit.json").exists() else {"decision": "ONLY_PROXY_AVAILABLE"}
    rows = []
    mode = "proxy_only"
    if not long.empty and cross.get("decision") in {"FREE_PIT_USABLE", "FREE_PIT_USABLE_WITH_WARNINGS"}:
        source_ids = sorted(long["source_id"].unique())
        sets = {sid: daily_sets(long, sid, dates) for sid in source_ids}
        for d in dates:
            present = [sets[sid].get(d, set()) for sid in source_ids if sets[sid].get(d)]
            if len(present) >= 2:
                counts = Counter()
                for s in present:
                    counts.update(s)
                threshold = math.ceil(len(present) / 2)
                tickers = sorted([t for t, c in counts.items() if c >= threshold])
                mode = "cross_source_consensus"
                source_ids_used = ",".join(source_ids)
                conf = "medium_high" if cross["decision"] == "FREE_PIT_USABLE" else "medium_with_warnings"
            elif len(present) == 1:
                tickers = sorted(present[0])
                mode = "single_source_best_effort"
                source_ids_used = ",".join(source_ids)
                conf = "low_medium_single_source"
            else:
                tickers = sorted(current_tickers())
                source_ids_used = "current_universe_proxy"
                conf = "proxy"
            rows.extend({"date": d, "ticker": t, "in_universe": True, "source_mode": mode, "source_ids": source_ids_used, "confidence": conf, "notes": "Free source universe; see cross-source audit."} for t in tickers)
    elif not long.empty:
        # Single-source best effort if available, explicitly not validated.
        source_id, sets = best_single_source(long, dates)
        mode = "single_source_best_effort"
        for d in dates:
            tickers = sorted(sets.get(d, set())) or sorted(current_tickers())
            source_ids_used = source_id if sets.get(d) else "current_universe_proxy_fallback"
            conf = "low_medium_single_source" if sets.get(d) else "proxy"
            rows.extend({"date": d, "ticker": t, "in_universe": True, "source_mode": mode, "source_ids": source_ids_used, "confidence": conf, "notes": "Single-source/free-source fallback; not institutionally validated."} for t in tickers)
    else:
        for d in dates:
            rows.extend({"date": d, "ticker": t, "in_universe": True, "source_mode": "proxy_only", "source_ids": "current_universe_proxy", "confidence": "proxy", "notes": "No normalized free PIT source; current universe proxy only."} for t in sorted(current_tickers()))
    uni = pd.DataFrame(rows)
    uni.to_csv(PHASE6B_ROOT / "tables" / "free_point_in_time_universe.csv", index=False)
    counts = uni.groupby("date")["ticker"].nunique().reset_index(name="ticker_count")
    counts.to_csv(PHASE6B_ROOT / "tables" / "free_pit_universe_daily_counts.csv", index=False)
    audit = {"source_mode": mode, "rows": int(len(uni)), "average_ticker_count": float(counts["ticker_count"].mean()), "min_ticker_count": int(counts["ticker_count"].min()), "max_ticker_count": int(counts["ticker_count"].max()), "cross_source_decision": cross.get("decision"), "validated": cross.get("decision") == "FREE_PIT_USABLE"}
    write_json(audit, PHASE6B_ROOT / "audit" / "free_pit_universe_build_audit.json")
    report = ["# Free PIT Universe Build", "", f"Source mode: {mode}", f"Validated: {audit['validated']}", f"Average ticker count: {audit['average_ticker_count']:.1f}", "", "```csv", counts.head(20).to_csv(index=False).strip(), "```"]
    write_md(report, PHASE6B_ROOT / "reports" / "free_pit_universe_build_report.md")
    log(f"DONE build free PIT mode={mode}", "risk_32_build_free_point_in_time_universe.log")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
