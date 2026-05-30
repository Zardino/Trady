#!/usr/bin/env python3
from __future__ import annotations

import time
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from download_utils import DATA_ROOT, DEFAULT_MANIFEST, LOG_DIR


def manifest_stats() -> tuple[pd.DataFrame, dict[str, int]]:
    if DEFAULT_MANIFEST.exists():
        df = pd.read_csv(DEFAULT_MANIFEST)
    else:
        df = pd.DataFrame(columns=["dataset_group", "status", "symbol"])
    stats = df["status"].fillna("unknown").value_counts().to_dict() if not df.empty else {}
    return df, {str(k): int(v) for k, v in stats.items()}


def latest_logs(n: int = 10) -> list[str]:
    lines = []
    for path in sorted(LOG_DIR.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]:
        try:
            lines.extend(path.read_text(encoding="utf-8").splitlines()[-n:])
        except Exception:
            continue
    return lines[-n:]


def render_plain() -> None:
    df, stats = manifest_stats()
    total = len(df)
    done = int(df["status"].isin(["success", "skipped"]).sum()) if total else 0
    print("\033c", end="")
    print("PaperBot Download Dashboard")
    print("=" * 32)
    print(f"Total manifest rows: {total}")
    print(f"Done success/skipped: {done}")
    for key in ["success", "failed", "skipped", "retry", "running"]:
        print(f"{key:>8}: {stats.get(key, 0)}")
    if not df.empty:
        print("\nBy category:")
        print(df.groupby(["dataset_group", "status"]).size().unstack(fill_value=0).tail(20).to_string())
    print("\nLatest logs:")
    for line in latest_logs():
        print(line[-160:])


def render_rich_once():
    from rich.console import Group
    from rich.panel import Panel
    from rich.progress import BarColumn, Progress, TextColumn
    from rich.table import Table

    df, stats = manifest_stats()
    total = max(1, len(df))
    done = int(df["status"].isin(["success", "skipped"]).sum()) if len(df) else 0
    progress = Progress(TextColumn("[bold]Total"), BarColumn(), TextColumn(f"{done}/{len(df)}"))
    task = progress.add_task("total", total=total, completed=done)
    table = Table(title="Status")
    table.add_column("status")
    table.add_column("count", justify="right")
    for key in sorted(stats):
        table.add_row(key, str(stats[key]))
    cats = Table(title="Categories")
    cats.add_column("dataset_group")
    cats.add_column("success", justify="right")
    cats.add_column("failed", justify="right")
    cats.add_column("skipped", justify="right")
    if not df.empty:
        pivot = df.groupby(["dataset_group", "status"]).size().unstack(fill_value=0).reset_index()
        for _, row in pivot.tail(18).iterrows():
            cats.add_row(str(row["dataset_group"]), str(row.get("success", 0)), str(row.get("failed", 0)), str(row.get("skipped", 0)))
    logs = "\n".join(latest_logs(12)) or "No logs yet."
    return Group(progress, table, cats, Panel(logs, title="Latest Logs"))


def run_dashboard(refresh_seconds: float = 1.0) -> None:
    try:
        from rich.live import Live
        with Live(render_rich_once(), refresh_per_second=1, screen=False) as live:
            while True:
                live.update(render_rich_once())
                time.sleep(refresh_seconds)
    except ImportError:
        while True:
            render_plain()
            time.sleep(refresh_seconds)


def main() -> None:
    run_dashboard()


if __name__ == "__main__":
    main()
