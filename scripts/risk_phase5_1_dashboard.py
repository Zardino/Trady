#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "SERIOUS_RISK_PHASE5_1"


def read_csv(rel: str) -> pd.DataFrame:
    p = OUT / rel
    if not p.exists():
        return pd.DataFrame()
    return pd.read_csv(p)


def read_text(rel: str) -> str:
    p = OUT / rel
    return p.read_text(encoding="utf-8") if p.exists() else f"Missing: {p}"


def read_json(rel: str) -> dict:
    p = OUT / rel
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def main() -> None:
    st.set_page_config(page_title="PaperBot Phase 5.1", layout="wide")
    st.title("Phase 5.1 - Metric Reconciliation Audit")
    decision = read_json("audit/phase5_1_final_decision.json")
    cost = read_json("audit/cost_application_audit.json")
    eq = read_json("audit/equity_curve_consistency.json")
    c1, c2, c3 = st.columns(3)
    c1.metric("Decision", decision.get("decision", "N/A"))
    c2.metric("Cost status", cost.get("status", "N/A"))
    c3.metric("Phase5-Phase3 gap", f"{eq.get('phase5_minus_phase3_return_gap', 0):.3f}" if eq else "N/A")
    tabs = st.tabs(["Executive Summary", "Metric Sources", "Equity Curves", "Cost Audit", "Final Recommendation"])
    with tabs[0]:
        st.markdown(read_text("reports/phase5_1_final_recommendation.md"))
    with tabs[1]:
        st.markdown(read_text("reports/metric_reconciliation_audit.md"))
        st.dataframe(read_csv("tables/champion_metric_sources.csv"), use_container_width=True)
    with tabs[2]:
        st.markdown(read_text("reports/equity_curve_consistency_report.md"))
        for img in ["charts/equity_curve_comparison.png", "charts/drawdown_comparison.png"]:
            p = OUT / img
            if p.exists():
                st.image(str(p))
        st.dataframe(read_csv("tables/equity_curve_consistency.csv"), use_container_width=True)
    with tabs[3]:
        st.markdown(read_text("reports/cost_application_audit.md"))
        st.dataframe(read_csv("tables/cost_application_audit.csv"), use_container_width=True)
    with tabs[4]:
        st.markdown(read_text("reports/phase5_1_final_recommendation.md"))
        st.dataframe(read_csv("tables/phase5_1_run_summary.csv"), use_container_width=True)


if __name__ == "__main__":
    main()
