#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
SERIOUS_ROOT = ROOT / "SERIOUS_MODEL"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore") if path.exists() else "File non ancora disponibile."


st.set_page_config(page_title="PaperBot Serious Model", layout="wide")
st.title("PaperBot Serious Model")
st.caption("Dashboard di controllo: segnali, backtest e readiness. Nessun broker collegato.")

if st.sidebar.button("Rigenera latest signals"):
    subprocess.Popen([sys.executable, str(ROOT / "scripts" / "serious_03_generate_champion_signals.py")], cwd=ROOT)
    st.sidebar.success("Processo avviato.")

st.header("Champion")
st.markdown(read_text(SERIOUS_ROOT / "reports" / "champion_model_report.md"))

st.header("Latest Signals")
latest_path = SERIOUS_ROOT / "signals" / "latest_signals.csv"
if latest_path.exists():
    latest = pd.read_csv(latest_path)
    st.dataframe(latest.head(50), use_container_width=True)
else:
    st.info("latest_signals.csv non ancora disponibile.")

st.header("Backtests")
summary_path = SERIOUS_ROOT / "reports" / "backtest_summary.csv"
if summary_path.exists():
    summary = pd.read_csv(summary_path)
    st.dataframe(summary, use_container_width=True)
    strategy = st.selectbox("Strategia", summary["strategy"].tolist())
    eq_path = SERIOUS_ROOT / "backtests" / strategy / "equity_curve.csv"
    if eq_path.exists():
        eq = pd.read_csv(eq_path)
        st.line_chart(eq.set_index("Date")["equity"])
else:
    st.info("backtest_summary.csv non ancora disponibile.")

st.header("Readiness")
st.markdown(read_text(SERIOUS_ROOT / "reports" / "paper_trading_readiness_report.md"))

