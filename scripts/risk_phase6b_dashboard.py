#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "SERIOUS_RISK_PHASE6B_FREE_PIT"


def read_csv(rel: str) -> pd.DataFrame:
    p = OUT / rel
    if not p.exists():
        return pd.DataFrame()
    return pd.read_csv(p)


def read_json(rel: str) -> dict:
    p = OUT / rel
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def read_text(rel: str) -> str:
    p = OUT / rel
    return p.read_text(encoding="utf-8") if p.exists() else f"Missing: {p}"


def show_image(rel: str) -> None:
    p = OUT / rel
    if p.exists():
        st.image(str(p), use_container_width=True)


def main() -> None:
    st.set_page_config(page_title="PaperBot Phase 6B", layout="wide")
    st.title("Phase 6B - Free Point-In-Time Data Recovery")
    decision = read_json("audit/phase6b_go_no_go.json")
    cross = read_json("audit/cross_source_audit.json")
    build = read_json("audit/free_pit_universe_build_audit.json")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Decision", decision.get("decision", "N/A"))
    c2.metric("Cross-source", cross.get("decision", "N/A"))
    c3.metric("Source mode", build.get("source_mode", "N/A"))
    c4.metric("Free PIT return", f"{decision.get('free_pit_return', 0):.3f}" if decision.get("free_pit_return") is not None else "N/A")
    if decision.get("warnings"):
        st.warning("\n".join(f"- {w}" for w in decision["warnings"]))
    tabs = st.tabs(["Sources", "Normalization", "Cross Audit", "Universe", "Backtest", "Decision", "Charts"])
    with tabs[0]:
        st.markdown(read_text("reports/free_source_collection_report.md"))
        st.dataframe(read_csv("tables/free_sources_inventory.csv"), use_container_width=True)
    with tabs[1]:
        st.markdown(read_text("reports/free_source_normalization_report.md"))
        st.dataframe(read_csv("tables/normalized_source_summary.csv"), use_container_width=True)
    with tabs[2]:
        st.markdown(read_text("reports/cross_source_audit_report.md"))
        st.dataframe(read_csv("tables/cross_source_daily_audit.csv"), use_container_width=True)
    with tabs[3]:
        st.markdown(read_text("reports/free_pit_universe_build_report.md"))
        st.dataframe(read_csv("tables/free_pit_universe_daily_counts.csv"), use_container_width=True)
    with tabs[4]:
        st.markdown(read_text("reports/free_pit_survivorship_impact_report.md"))
        st.dataframe(read_csv("tables/free_pit_survivorship_impact_summary.csv"), use_container_width=True)
    with tabs[5]:
        st.markdown(read_text("reports/phase6b_go_no_go.md"))
        st.dataframe(read_csv("tables/phase6b_decision_summary.csv"), use_container_width=True)
    with tabs[6]:
        show_image("charts/equity_curve_free_pit_comparison.png")
        show_image("charts/drawdown_free_pit_comparison.png")
        show_image("charts/free_pit_constituent_count.png")


if __name__ == "__main__":
    main()
