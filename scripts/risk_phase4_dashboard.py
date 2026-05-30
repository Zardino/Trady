#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
PHASE4 = ROOT / "SERIOUS_RISK_PHASE4"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore") if path.exists() else "File non ancora disponibile."


st.set_page_config(page_title="PaperBot Phase 4 Validation", layout="wide")
st.title("PaperBot Phase 4 - Anti-Leakage & Robustness")
st.caption("Solo validazione backtest. Nessun broker collegato, nessun ordine inviato.")

decision_path = PHASE4 / "audit" / "go_no_go_decision.json"
decision = {}
if decision_path.exists():
    decision = json.loads(decision_path.read_text(encoding="utf-8"))

st.header("Executive Summary")
st.metric("Decisione finale", decision.get("decision", "Non disponibile"))
if decision:
    realistic = decision.get("realistic_cost_metrics", {})
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Return realistic", f"{realistic.get('total_return', float('nan')):.1%}")
    c2.metric("Sharpe realistic", f"{realistic.get('sharpe', float('nan')):.2f}")
    c3.metric("Max DD realistic", f"{realistic.get('max_drawdown', float('nan')):.1%}")
    c4.metric("Survivorship", decision.get("survivorship_risk", "n/a"))

st.header("Anti-Leakage Audit")
anti_path = PHASE4 / "tables" / "anti_leakage_summary.csv"
if anti_path.exists():
    st.dataframe(pd.read_csv(anti_path), use_container_width=True)
neg_path = PHASE4 / "tables" / "negative_controls.csv"
if neg_path.exists():
    st.subheader("Negative Controls")
    st.dataframe(pd.read_csv(neg_path), use_container_width=True)

st.header("Walk-Forward Robustness")
wf_path = PHASE4 / "tables" / "walkforward_metrics.csv"
if wf_path.exists():
    wf = pd.read_csv(wf_path)
    st.dataframe(wf, use_container_width=True)
for img in ["walkforward_returns.png", "walkforward_drawdowns.png"]:
    path = PHASE4 / "charts" / img
    if path.exists():
        st.image(str(path))

st.header("Cost Stress")
cost_path = PHASE4 / "tables" / "cost_stress_metrics.csv"
if cost_path.exists():
    st.dataframe(pd.read_csv(cost_path), use_container_width=True)
img = PHASE4 / "charts" / "cost_stress_equity_curves.png"
if img.exists():
    st.image(str(img))

st.header("Survivorship Bias")
st.markdown(read_text(PHASE4 / "reports" / "survivorship_bias_report.md"))

st.header("Final Report")
st.markdown(read_text(PHASE4 / "reports" / "go_no_go_paper_trading.md"))
