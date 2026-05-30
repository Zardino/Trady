#!/usr/bin/env python3
from __future__ import annotations

import json
import math

import pandas as pd

from risk_phase6b_utils import PHASE6B_ROOT, backtest_dates, config, ensure_dirs, log, write_json, write_md


def daily_sets(long: pd.DataFrame, source_id: str, dates: list[pd.Timestamp], max_staleness_days: int = 370) -> dict[pd.Timestamp, set[str]]:
    src = long[long["source_id"] == source_id].copy()
    if src.empty:
        return {}
    src["date"] = pd.to_datetime(src["date"]).dt.tz_localize(None)
    by_date = {pd.Timestamp(d): set(g["ticker"]) for d, g in src.groupby("date", sort=True)}
    source_dates = sorted(by_date)
    out = {}
    j = -1
    for d in dates:
        while j + 1 < len(source_dates) and source_dates[j + 1] <= d:
            j += 1
        if j >= 0 and (d - source_dates[j]).days <= max_staleness_days:
            out[d] = by_date[source_dates[j]]
    return out


def main() -> int:
    ensure_dirs()
    log("START cross-source audit", "risk_31_free_pit_cross_source_audit.log")
    cfg = config()
    dates = [pd.Timestamp(d) for d in backtest_dates()]
    long_path = PHASE6B_ROOT / "tables" / "normalized_membership_long.csv"
    long = pd.read_csv(long_path) if long_path.exists() else pd.DataFrame()
    if long.empty:
        audit = {"decision": "ONLY_PROXY_AVAILABLE", "reason": "No normalized free PIT source rows.", "average_disagreement_pct": None, "comparable_sources": 0}
        write_json(audit, PHASE6B_ROOT / "audit" / "cross_source_audit.json")
        pd.DataFrame().to_csv(PHASE6B_ROOT / "tables" / "cross_source_daily_audit.csv", index=False)
        pd.DataFrame().to_csv(PHASE6B_ROOT / "tables" / "cross_source_disagreements.csv", index=False)
        write_md(["# Cross-Source Audit", "", "No normalized free PIT source rows were available."], PHASE6B_ROOT / "reports" / "cross_source_audit_report.md")
        print(json.dumps(audit, indent=2))
        return 0
    source_ids = sorted(long["source_id"].unique())
    sets = {sid: daily_sets(long, sid, dates) for sid in source_ids}
    rows = []
    disagreements = []
    for d in dates:
        present = {sid: sets[sid].get(d, set()) for sid in source_ids if d in sets[sid] and sets[sid].get(d)}
        counts = {sid: len(v) for sid, v in present.items()}
        if len(present) >= 2:
            union = set().union(*present.values())
            inter = set.intersection(*present.values()) if present else set()
            disagreement_pct = 100.0 * (1.0 - len(inter) / len(union)) if union else math.nan
            for sid, tickers in present.items():
                diff = sorted(union - tickers)[:200]
                if diff:
                    disagreements.append({"date": d, "source_id": sid, "missing_vs_union_count": len(union - tickers), "examples": ",".join(diff[:20])})
        else:
            union = set().union(*present.values()) if present else set()
            inter = union
            disagreement_pct = math.nan
        rows.append({"date": d, "source_count": len(present), "union_count": len(union), "intersection_count": len(inter), "average_source_count": sum(counts.values()) / len(counts) if counts else 0, "disagreement_pct": disagreement_pct, **{f"count_{sid}": counts.get(sid, 0) for sid in source_ids}})
    daily = pd.DataFrame(rows)
    daily.to_csv(PHASE6B_ROOT / "tables" / "cross_source_daily_audit.csv", index=False)
    dis = pd.DataFrame(disagreements)
    dis.to_csv(PHASE6B_ROOT / "tables" / "cross_source_disagreements.csv", index=False)
    comparable = daily[daily["source_count"] >= 2]
    avg_dis = float(comparable["disagreement_pct"].mean()) if len(comparable) else None
    avg_const = float(daily["average_source_count"].mean()) if len(daily) else 0
    min_const = float(daily["average_source_count"].min()) if len(daily) else 0
    coverage = float((daily["source_count"] > 0).mean()) if len(daily) else 0
    if len(comparable) < 0.8 * len(daily):
        decision = "ONLY_PROXY_AVAILABLE" if daily["source_count"].max() < 2 else "FREE_PIT_NOT_USABLE"
    elif avg_const < cfg["minimum_average_constituents"] or min_const < cfg["minimum_daily_constituents"]:
        decision = "FREE_PIT_NOT_USABLE"
    elif avg_dis is not None and avg_dis > cfg["max_allowed_source_disagreement_pct"]:
        decision = "FREE_PIT_USABLE_WITH_WARNINGS"
    else:
        decision = "FREE_PIT_USABLE"
    audit = {"decision": decision, "source_ids": source_ids, "comparable_sources": int(daily["source_count"].max()), "coverage_ratio": coverage, "average_disagreement_pct": avg_dis, "average_constituents": avg_const, "minimum_constituents": min_const}
    write_json(audit, PHASE6B_ROOT / "audit" / "cross_source_audit.json")
    report = ["# Cross-Source Audit", "", f"Decision: {decision}", f"Sources: {', '.join(source_ids)}", f"Coverage ratio: {coverage:.2%}", f"Average disagreement pct: {avg_dis}", "", "```csv", daily.head(30).to_csv(index=False).strip(), "```"]
    write_md(report, PHASE6B_ROOT / "reports" / "cross_source_audit_report.md")
    log(f"DONE cross-source audit decision={decision}", "risk_31_free_pit_cross_source_audit.log")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
