#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
RISK_ROOT = ROOT / "SERIOUS_RISK_MANAGED"
SERIOUS_ROOT = ROOT / "SERIOUS_MODEL"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore") if path.exists() else "File non ancora disponibile."


st.set_page_config(page_title="PaperBot Risk Managed", layout="wide")
st.title("PaperBot Risk Managed")
st.caption("Dashboard di rischio e simulazione. Nessun broker collegato.")

summary_path = RISK_ROOT / "reports" / "risk_strategy_summary.csv"
if summary_path.exists():
    summary = pd.read_csv(summary_path)
    st.header("Confronto strategie")
    st.dataframe(summary, use_container_width=True)
    strategy = st.selectbox("Strategia", summary[summary["family"] == "risk_managed"]["strategy"].tolist())
    eq_path = RISK_ROOT / "backtests" / strategy / "equity_curve.csv"
    trades_path = RISK_ROOT / "backtests" / strategy / "trades.csv"
    if eq_path.exists():
        eq = pd.read_csv(eq_path)
        eq["drawdown"] = eq["equity"] / eq["equity"].cummax() - 1.0
        c1, c2 = st.columns(2)
        c1.line_chart(eq.set_index("Date")["equity"])
        c2.line_chart(eq.set_index("Date")["drawdown"])
    if trades_path.exists():
        st.header("Trades")
        st.dataframe(pd.read_csv(trades_path).head(500), use_container_width=True)
else:
    st.info("risk_strategy_summary.csv non ancora disponibile.")

st.header("Latest top BUY")
latest_path = SERIOUS_ROOT / "signals" / "latest_signals.csv"
if latest_path.exists():
    st.dataframe(pd.read_csv(latest_path).head(50), use_container_width=True)

st.header("Readiness V2")
st.markdown(read_text(RISK_ROOT / "reports" / "paper_trading_readiness_v2.md"))

