#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
RISK3_ROOT = ROOT / "SERIOUS_RISK_PHASE3"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore") if path.exists() else "File non ancora disponibile."


st.set_page_config(page_title="PaperBot Risk Phase 3", layout="wide")
st.title("PaperBot Risk Phase 3")
st.caption("Regime filter, soft volatility targeting, cash guard e drawdown throttle. Nessun broker collegato.")

summary_path = RISK3_ROOT / "reports" / "regime_strategy_summary.csv"
if summary_path.exists():
    summary = pd.read_csv(summary_path)
    phase3 = summary[summary["family"] == "phase3_regime"].copy()
    champion = phase3.sort_values("phase3_score", ascending=False).iloc[0]
    st.success(f"Champion: {champion['strategy']} | Return {champion['total_return']:.1%} | Sharpe {champion['sharpe']:.2f} | DD {champion['max_drawdown']:.1%}")
    st.dataframe(summary, use_container_width=True)
    strategy = st.selectbox("Strategia", phase3["strategy"].tolist(), index=phase3["strategy"].tolist().index(champion["strategy"]))
    eq_path = RISK3_ROOT / "backtests" / strategy / "equity_curve.csv"
    trades_path = RISK3_ROOT / "backtests" / strategy / "trades.csv"
    if eq_path.exists():
        eq = pd.read_csv(eq_path)
        eq["drawdown"] = eq["equity"] / eq["equity"].cummax() - 1.0
        cols = st.columns(3)
        cols[0].line_chart(eq.set_index("Date")["equity"])
        cols[1].line_chart(eq.set_index("Date")["drawdown"])
        if "exposure" in eq:
            cols[2].line_chart(eq.set_index("Date")["exposure"])
        bench = eq[["Date", "equity"]].copy()
        initial = bench["equity"].iloc[0]
        bench["strategy_return"] = bench["equity"] / initial - 1.0
        if "spy_period_return" in eq:
            bench["spy_return"] = (1.0 + eq["spy_period_return"].fillna(0.0)).cumprod() - 1.0
        if "equal_weight_period_return" in eq:
            bench["equal_weight_return"] = (1.0 + eq["equal_weight_period_return"].fillna(0.0)).cumprod() - 1.0
        st.line_chart(bench.set_index("Date")[[c for c in bench.columns if c != "Date"]])
    if trades_path.exists():
        st.subheader("Trades")
        st.dataframe(pd.read_csv(trades_path).head(500), use_container_width=True)
else:
    st.info("Esegui prima: python scripts/risk_phase3_run_all.py")

st.header("Readiness V3")
st.markdown(read_text(RISK3_ROOT / "reports" / "paper_trading_readiness_v3.md"))

