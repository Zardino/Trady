#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st


ROOT = Path(__file__).resolve().parents[1]
PHASE5_ROOT = ROOT / "SERIOUS_RISK_PHASE5"


def read_csv(rel: str) -> pd.DataFrame:
    path = PHASE5_ROOT / rel
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception as exc:
        st.warning(f"Impossibile leggere {rel}: {exc}")
        return pd.DataFrame()


def read_text(rel: str) -> str:
    path = PHASE5_ROOT / rel
    if not path.exists():
        return f"File non ancora disponibile: {path}"
    return path.read_text(encoding="utf-8")


def read_json(rel: str) -> dict:
    path = PHASE5_ROOT / rel
    if not path.exists():
        return {}
    try:
        import json

        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def show_table(title: str, rel: str) -> None:
    st.subheader(title)
    df = read_csv(rel)
    if df.empty:
        st.info(f"Nessun dato disponibile: {rel}")
    else:
        st.dataframe(df, use_container_width=True)


def show_image(title: str, rel: str) -> None:
    path = PHASE5_ROOT / rel
    if path.exists():
        st.subheader(title)
        st.image(str(path))


def main() -> None:
    st.set_page_config(page_title="PaperBot Phase 5", layout="wide")
    st.title("PaperBot Phase 5 - Bias Fix & Signal Attribution")
    decision = read_json("audit/phase5_decision.json")
    model_value = read_json("audit/model_value_judgment.json")
    lagged = read_json("audit/lagged_signal_diagnosis.json")
    pit = read_json("audit/point_in_time_constituents_audit.json")

    st.header("Executive Summary")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Decisione", decision.get("decision", "N/A"))
    c2.metric("Model value", model_value.get("judgment", "N/A"))
    c3.metric("Lagged signal", lagged.get("interpretation", "N/A"))
    c4.metric("Survivorship", pit.get("survivorship_bias_risk", "N/A"))
    if decision.get("warnings"):
        st.warning("\n".join(f"- {w}" for w in decision["warnings"]))

    tabs = st.tabs(
        [
            "Point-in-Time",
            "Survivorship",
            "Attribution",
            "Lagged Signal",
            "Ablation",
            "Final Report",
        ]
    )
    with tabs[0]:
        st.markdown(read_text("reports/point_in_time_constituents_audit.md"))
        show_table("Candidate files", "tables/constituents_candidate_files.csv")
        st.markdown(read_text("data_requirements/sp500_point_in_time_schema.md"))
    with tabs[1]:
        st.markdown(read_text("reports/survivorship_sensitivity_report.md"))
        show_table("Survivorship stress scenarios", "tables/survivorship_sensitivity_metrics.csv")
        show_image("Return stress", "charts/survivorship_sensitivity_returns.png")
        show_image("Drawdown stress", "charts/survivorship_sensitivity_drawdowns.png")
    with tabs[2]:
        st.markdown(read_text("reports/signal_attribution_report.md"))
        show_table("Signal attribution metrics", "tables/signal_attribution_metrics.csv")
        show_image("Attribution comparison", "charts/signal_attribution_comparison.png")
    with tabs[3]:
        st.markdown(read_text("reports/lagged_signal_diagnosis.md"))
        show_table("Top20 overlap", "tables/lagged_signal_overlap.csv")
        show_table("Score stability", "tables/score_stability.csv")
        show_table("Rebalance redundancy", "tables/rebalance_redundancy.csv")
        show_image("Overlap by lag", "charts/top20_overlap_by_lag.png")
        show_image("Rebalance frequency comparison", "charts/rebalance_frequency_comparison.png")
    with tabs[4]:
        st.markdown(read_text("reports/model_vs_regime_ablation_report.md"))
        show_table("Model vs regime ablation", "tables/model_vs_regime_ablation.csv")
        show_image("Ablation chart", "charts/model_vs_regime_ablation.png")
    with tabs[5]:
        st.markdown(read_text("reports/phase5_go_no_go.md"))
        show_table("Run summary", "tables/phase5_run_summary.csv")


if __name__ == "__main__":
    main()
