#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "SERIOUS_RISK_PHASE6"


def read_csv(rel: str) -> pd.DataFrame:
    p = OUT / rel
    if not p.exists():
        return pd.DataFrame()
    return pd.read_csv(p)


def read_json(rel: str) -> dict:
    p = OUT / rel
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def read_text(rel: str) -> str:
    p = OUT / rel
    return p.read_text(encoding="utf-8") if p.exists() else f"Missing: {p}"


def show_image(rel: str) -> None:
    p = OUT / rel
    if p.exists():
        st.image(str(p), use_container_width=True)


def main() -> None:
    st.set_page_config(page_title="PaperBot Phase 6", layout="wide")
    st.title("Phase 6 - Point-In-Time Universe Fix")
    decision = read_json("audit/phase6_go_no_go.json")
    source = read_json("audit/universe_source_audit.json")
    impact = read_json("audit/survivorship_impact_audit.json")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Decision", decision.get("decision", "N/A"))
    c2.metric("True PIT", str(decision.get("true_point_in_time_available", "N/A")))
    c3.metric("Mode", source.get("phase6_mode", "N/A"))
    c4.metric("Impact", impact.get("status", "N/A"))
    if decision.get("warnings"):
        st.warning("\n".join(f"- {w}" for w in decision["warnings"]))
    tabs = st.tabs(["Executive Summary", "Universe Audit", "Universe Build", "Impact Test", "Charts", "Reports"])
    with tabs[0]:
        st.markdown(read_text("reports/phase6_go_no_go.md"))
        st.dataframe(read_csv("tables/phase6_decision_summary.csv"), use_container_width=True)
    with tabs[1]:
        st.markdown(read_text("reports/universe_source_audit.md"))
        st.dataframe(read_csv("tables/discovered_universe_files.csv"), use_container_width=True)
    with tabs[2]:
        st.markdown(read_text("reports/point_in_time_universe_build.md"))
        st.dataframe(read_csv("tables/universe_proxy_summary.csv"), use_container_width=True)
    with tabs[3]:
        st.markdown(read_text("reports/survivorship_impact_report.md"))
        st.dataframe(read_csv("tables/survivorship_impact_summary.csv"), use_container_width=True)
    with tabs[4]:
        show_image("charts/equity_curve_phase6_comparison.png")
        show_image("charts/drawdown_phase6_comparison.png")
    with tabs[5]:
        st.markdown(read_text("reports/universe_source_audit.md"))
        st.markdown(read_text("reports/point_in_time_universe_build.md"))
        st.markdown(read_text("reports/survivorship_impact_report.md"))
        st.markdown(read_text("reports/phase6_go_no_go.md"))


if __name__ == "__main__":
    main()
