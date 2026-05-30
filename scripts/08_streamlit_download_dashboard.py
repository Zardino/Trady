#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from download_utils import DEFAULT_MANIFEST, LOG_DIR


def main() -> None:
    try:
        import streamlit as st
    except ImportError:
        print("Streamlit non installato. Installa opzionalmente con: pip install streamlit")
        return
    st.set_page_config(page_title="PaperBot Download Dashboard", layout="wide")
    st.title("PaperBot Download Dashboard")
    if DEFAULT_MANIFEST.exists():
        df = pd.read_csv(DEFAULT_MANIFEST)
    else:
        df = pd.DataFrame(columns=["dataset_group", "symbol", "status", "rows", "file_path", "last_error"])
    total = len(df)
    done = int(df["status"].isin(["success", "skipped"]).sum()) if total else 0
    st.progress(done / total if total else 0)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total", total)
    c2.metric("Success", int((df["status"] == "success").sum()) if total else 0)
    c3.metric("Skipped", int((df["status"] == "skipped").sum()) if total else 0)
    c4.metric("Failed", int((df["status"] == "failed").sum()) if total else 0)
    if not df.empty:
        st.subheader("Completamento per categoria")
        st.bar_chart(df.groupby(["dataset_group", "status"]).size().unstack(fill_value=0))
        st.subheader("Ultimi errori")
        st.dataframe(df[df["status"] == "failed"].tail(50))
        st.subheader("Manifest")
        st.dataframe(df.tail(500))
    st.subheader("Ultimi log")
    logs = []
    for path in sorted(LOG_DIR.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)[:8]:
        logs.extend(path.read_text(encoding="utf-8").splitlines()[-20:])
    st.code("\n".join(logs[-100:]))


if __name__ == "__main__":
    main()
