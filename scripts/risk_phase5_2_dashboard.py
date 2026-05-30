#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "SERIOUS_RISK_PHASE5_2"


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
    st.set_page_config(page_title="PaperBot Phase 5.2", layout="wide")
    st.title("Phase 5.2 - Fixed Signal Attribution Rerun")
    decision = read_json("audit/phase5_2_decision.json")
    model = read_json("audit/fixed_model_value_judgment.json")
    lag = read_json("audit/fixed_lagged_signal_diagnosis.json")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Decision", decision.get("decision", "N/A"))
    c2.metric("Official return", f"{decision.get('official_champion_return', 0):.4f}" if decision else "N/A")
    c3.metric("Model value", model.get("judgment", "N/A"))
    c4.metric("Lagged", lag.get("interpretation", "N/A"))
    tabs = st.tabs(["Summary", "Official Champion", "Attribution", "Lagged", "Ablation", "Decision"])
    with tabs[0]:
        st.markdown(read_text("reports/phase5_2_go_no_go.md"))
        st.dataframe(read_csv("tables/phase5_2_run_summary.csv"), use_container_width=True)
    with tabs[1]:
        df = read_csv("tables/fixed_signal_attribution_metrics.csv")
        if not df.empty:
            st.dataframe(df[df["variant"] == "CHAMPION_OFFICIAL"], use_container_width=True)
    with tabs[2]:
        st.markdown(read_text("reports/fixed_signal_attribution_report.md"))
        st.dataframe(read_csv("tables/fixed_signal_attribution_metrics.csv"), use_container_width=True)
        show_image("charts/fixed_signal_attribution_comparison.png")
    with tabs[3]:
        st.markdown(read_text("reports/fixed_lagged_signal_diagnosis.md"))
        st.dataframe(read_csv("tables/fixed_lagged_signal_overlap.csv"), use_container_width=True)
        st.dataframe(read_csv("tables/fixed_lagged_signal_metrics.csv"), use_container_width=True)
        show_image("charts/fixed_top20_overlap_by_lag.png")
    with tabs[4]:
        st.markdown(read_text("reports/fixed_model_vs_regime_ablation_report.md"))
        st.dataframe(read_csv("tables/fixed_model_vs_regime_ablation.csv"), use_container_width=True)
        show_image("charts/fixed_model_vs_regime_ablation.png")
    with tabs[5]:
        st.markdown(read_text("reports/phase5_2_go_no_go.md"))


if __name__ == "__main__":
    main()
