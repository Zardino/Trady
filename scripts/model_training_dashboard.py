#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st

from model_signal_builder import MODEL_ROOT, ROOT, is_pid_running, tail_file, terminate_pid, utc_now_iso, write_json

MODES = ["smoke", "fast", "full"]
PHASE_FILES = {
    "train": lambda mode: MODEL_ROOT / "predictions" / mode / "validation_predictions.parquet",
    "eval": lambda mode: MODEL_ROOT / "predictions" / mode / "test_predictions.parquet",
    "forward": lambda mode: MODEL_ROOT / "signals" / mode / "latest_signals.csv",
    "health": lambda mode: MODEL_ROOT / "reports" / mode / "model_health_report.md",
}


def state_path() -> Path:
    return MODEL_ROOT / "dashboard_state.json"


def pid_path(mode: str) -> Path:
    return MODEL_ROOT / "logs" / f"dashboard_{mode}.pid"


def dashboard_log_path(mode: str) -> Path:
    return MODEL_ROOT / "logs" / f"dashboard_run_{mode}.log"


def load_state() -> dict:
    if state_path().exists():
        return json.loads(state_path().read_text(encoding="utf-8"))
    return {
        "last_selected_mode": "smoke",
        "last_started_at": "",
        "last_pid": None,
        "last_status": "idle",
        "last_error": "",
        "updated_at": utc_now_iso(),
    }


def save_state(data: dict) -> None:
    data["updated_at"] = utc_now_iso()
    write_json(data, state_path())


def read_pid(mode: str) -> int | None:
    p = pid_path(mode)
    if not p.exists():
        return None
    try:
        return int(p.read_text(encoding="utf-8").strip())
    except Exception:
        return None


def start_process(mode: str) -> str:
    pid = read_pid(mode)
    if pid and is_pid_running(pid):
        return f"Processo gia' in esecuzione per {mode}, PID {pid}."
    MODEL_ROOT.joinpath("logs").mkdir(parents=True, exist_ok=True)
    log_file = dashboard_log_path(mode).open("a", encoding="utf-8")
    cmd = [sys.executable, str(ROOT / "scripts" / "model_run_all.py"), "--mode", mode]
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=log_file, stderr=subprocess.STDOUT)
    pid_path(mode).write_text(str(proc.pid), encoding="utf-8")
    state = load_state()
    state.update({
        "last_selected_mode": mode,
        "last_started_at": utc_now_iso(),
        "last_pid": proc.pid,
        "last_status": "running",
        "last_error": "",
    })
    save_state(state)
    return f"Avviato {mode}, PID {proc.pid}."


def stop_process(mode: str) -> str:
    pid = read_pid(mode)
    if not pid or not is_pid_running(pid):
        return "Nessun processo attivo da fermare."
    ok = terminate_pid(pid)
    state = load_state()
    state.update({
        "last_selected_mode": mode,
        "last_pid": pid,
        "last_status": "stopped" if ok else "stop_failed",
        "last_error": "" if ok else "Impossibile fermare il processo",
    })
    save_state(state)
    return "Processo fermato." if ok else "Stop fallito."


def phase_status(mode: str) -> dict[str, str]:
    pid = read_pid(mode)
    running = bool(pid and is_pid_running(pid))
    out: dict[str, str] = {}
    previous_done = True
    for phase, path_fn in PHASE_FILES.items():
        if path_fn(mode).exists():
            out[phase] = "success"
        elif running and previous_done:
            out[phase] = "running"
            previous_done = False
        else:
            out[phase] = "pending"
            previous_done = False
    return out


def load_json_file(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def metric_value(metrics: dict, key: str):
    val = metrics.get(key)
    if isinstance(val, float):
        return round(val, 6)
    return val


def main() -> None:
    st.set_page_config(page_title="PaperBot Training", layout="wide")
    st.markdown(
        """
        <style>
        .stApp { background: #0f1116; color: #e8e8e8; }
        [data-testid="stSidebar"] { background: #0e1117; border-right: 1px solid #1e2530; }
        div[data-testid="stMetricValue"] { color: #f4f4f4; font-weight: 600; }
        div[data-testid="stMetricLabel"] { color: #6b7a99; font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.07em; }
        div[data-testid="stMetric"] { background: #1a1f2e; border: 1px solid #2a3045; border-radius: 10px; padding: 0.7rem 1rem; }
        .pb-warn { background: #431407; border: 1px solid #7c2d12; border-radius: 8px; padding: 0.6rem 0.9rem; color: #fbbf24; font-size: 0.88rem; margin-bottom: 0.5rem; }
        .log-box { background: #0d1117; border: 1px solid #1e2530; border-radius: 8px; padding: 0.8rem 1rem; font-family: monospace; font-size: 0.78rem; color: #94a3b8; max-height: 320px; overflow-y: auto; white-space: pre-wrap; word-break: break-all; }
        h1, h2, h3 { color: #e2e8f0; }
        #MainMenu { visibility: hidden; } footer { visibility: hidden; } header { visibility: hidden; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    state = load_state()

    st.sidebar.title("PaperBot Training")
    default_index = MODES.index(state.get("last_selected_mode", "smoke")) if state.get("last_selected_mode") in MODES else 0
    mode = st.sidebar.selectbox("Modalita'", MODES, index=default_index)
    auto_refresh = st.sidebar.checkbox("Auto-refresh", value=False)
    refresh_seconds = st.sidebar.number_input("Refresh secondi", min_value=2, max_value=60, value=5)
    if st.sidebar.button("▶ Avvia test smoke", use_container_width=True, type="primary"):
        st.sidebar.info(start_process("smoke"))
        st.rerun()

    if mode == "full":
        st.sidebar.markdown(
            '<div class="pb-warn">⚠️ <strong>FULL</strong> può richiedere ore.'
            ' Avvialo solo dopo aver validato <em>fast</em>.</div>',
            unsafe_allow_html=True,
        )

    col_a, col_b = st.sidebar.columns(2)
    with col_a:
        if st.button("▶ Avvia training selezionato", use_container_width=True):
            st.sidebar.info(start_process(mode))
            st.rerun()
    with col_b:
        if st.button("⏹ Ferma processo", use_container_width=True):
            st.sidebar.warning(stop_process(mode))
            st.rerun()
    if st.sidebar.button("↺ Aggiorna stato", use_container_width=True):
        st.rerun()

    pid = read_pid(mode)
    running = bool(pid and is_pid_running(pid))
    status = "running" if running else state.get("last_status", "idle")
    started = state.get("last_started_at", "")

    st.title("📈 PaperBot Training Dashboard")
    st.markdown("##### Signal Engine Monitor")
    st.markdown("---")

    st.header("Stato")
    elapsed_str = "—"
    if started:
        try:
            from datetime import datetime as _dt
            import datetime as _datetime
            started_dt = _dt.fromisoformat(started)
            delta = _dt.utcnow() - started_dt
            total_s = int(delta.total_seconds())
            elapsed_str = f"{total_s // 3600:02d}h {(total_s % 3600) // 60:02d}m {total_s % 60:02d}s"
        except Exception:
            pass
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Mode", mode.upper())
    c2.metric("Stato", status)
    c3.metric("PID", pid if pid else "—")
    c4.metric("Ultimo update", state.get("updated_at", "—"))
    c5.metric("Elapsed", elapsed_str)

    st.header("Progress")
    statuses = phase_status(mode)
    progress_order = ["train", "eval", "forward", "health"]
    completed = sum(1 for v in statuses.values() if v == "success")
    st.progress(completed / len(progress_order))
    st.dataframe(pd.DataFrame([{"fase": k, "stato": statuses[k]} for k in progress_order]), use_container_width=True, hide_index=True)

    st.header("Log live")
    log_choices = [
        f"train_{mode}.log",
        f"eval_{mode}.log",
        f"forward_{mode}.log",
        f"health_{mode}.log",
        f"dashboard_run_{mode}.log",
        f"model_run_all_{mode}.log",
    ]
    selected_log = st.selectbox("Log", log_choices)
    st.code(tail_file(MODEL_ROOT / "logs" / selected_log, 200) or "Log non ancora disponibile.")

    st.header("Metriche")
    validation_metrics = load_json_file(MODEL_ROOT / "models" / mode / "validation_metrics.json")
    test_metrics = load_json_file(MODEL_ROOT / "models" / mode / "test_metrics.json")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Validation RMSE", metric_value(validation_metrics, "rmse"))
    m2.metric("Validation MAE", metric_value(validation_metrics, "mae"))
    m3.metric("Test Spearman", metric_value(test_metrics, "spearman"))
    m4.metric("Test AUC", metric_value(test_metrics, "auc"))

    topk_path = MODEL_ROOT / "reports" / mode / "topk_test_analysis.csv"
    if topk_path.exists():
        st.subheader("Top-K Test Analysis")
        st.dataframe(pd.read_csv(topk_path), use_container_width=True, hide_index=True)
    summary_path = MODEL_ROOT / "reports" / mode / "test_summary.csv"
    if summary_path.exists():
        st.subheader("Distribuzione/Qualita' Segnali Test")
        st.dataframe(pd.read_csv(summary_path), use_container_width=True, hide_index=True)
    forward_summary = MODEL_ROOT / "reports" / mode / "forward_signal_summary.csv"
    if forward_summary.exists():
        st.subheader("Forward Signal Summary")
        st.dataframe(pd.read_csv(forward_summary), use_container_width=True, hide_index=True)

    st.header("Segnali — Top 20 BUY")
    latest_path = MODEL_ROOT / "signals" / mode / "latest_signals.csv"
    if latest_path.exists():
        latest = pd.read_csv(latest_path)
        cols = [
            "Date", "ticker", "sector", "Close", "daily_rank", "signal_score",
            "confidence", "final_signal", "signal_strength",
            "predicted_excess_return_5d", "probability_top_20pct",
        ]
        if "final_signal" in latest.columns:
            latest = latest[latest["final_signal"].str.upper() == "BUY"]
        show = latest[[c for c in cols if c in latest.columns]].head(20)
        if show.empty:
            st.info("Nessun segnale BUY disponibile.")
        else:
            st.dataframe(show, use_container_width=True, hide_index=True)
    else:
        st.info("Segnali non ancora disponibili per questa modalità.")

    st.header("Health")
    health_path = MODEL_ROOT / "reports" / mode / "model_health_report.md"
    if health_path.exists():
        st.markdown(health_path.read_text(encoding="utf-8"))
    else:
        st.info("Health report non ancora disponibile.")

    state["last_selected_mode"] = mode
    if running:
        state["last_status"] = "running"
        state["last_pid"] = pid
    save_state(state)

    if auto_refresh:
        time.sleep(int(refresh_seconds))
        st.rerun()


if __name__ == "__main__":
    main()
