#!/usr/bin/env python3
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from download_utils import ROOT, ensure_dirs

DATA_EXTS = {".parquet", ".csv", ".json", ".xlsx", ".sqlite", ".db"}


def simple_markdown_table(df: pd.DataFrame) -> str:
    if df.empty:
        return "No rows."
    text_df = df.astype(str)
    headers = list(text_df.columns)
    rows = text_df.values.tolist()
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def infer_ticker(path: Path) -> str:
    parts = path.relative_to(ROOT).parts
    if len(parts) >= 3 and parts[0] == "AZIONI":
        return parts[1]
    return ""


def classify_dataset(path: Path) -> str:
    name = path.name.lower()
    if name == "history.parquet":
        return "price_history"
    if "income" in name or "balance" in name or "cashflow" in name:
        return "fundamentals"
    if "dividend" in name:
        return "dividends"
    if "split" in name:
        return "splits"
    if "news" in name:
        return "news"
    if "recommend" in name:
        return "recommendations"
    if "info" in name:
        return "company_info"
    return path.suffix.lstrip(".")


def read_profile(path: Path) -> dict[str, object]:
    rows = ""
    cols = ""
    columns = ""
    first_date = ""
    last_date = ""
    status = "OK"
    try:
        if path.suffix == ".parquet":
            df = pd.read_parquet(path)
        elif path.suffix == ".csv":
            df = pd.read_csv(path)
        elif path.suffix == ".json":
            df = pd.read_json(path)
        elif path.suffix == ".xlsx":
            df = pd.read_excel(path)
        else:
            df = pd.DataFrame()
            status = "WARNING"
        if not df.empty:
            rows = len(df)
            cols = len(df.columns)
            columns = ", ".join(map(str, df.columns[:15]))
            date_candidates = [c for c in df.columns if "date" in str(c).lower() or "time" in str(c).lower()]
            if date_candidates:
                dt = pd.to_datetime(df[date_candidates[0]], errors="coerce", utc=True)
                if dt.notna().any():
                    first_date = dt.min().date().isoformat()
                    last_date = dt.max().date().isoformat()
            if df.isna().all(axis=0).any():
                status = "WARNING"
        else:
            rows = 0
            cols = 0
            status = "WARNING"
    except Exception as exc:
        status = f"INCOMPLETE: {type(exc).__name__}"
    return {
        "path": str(path.relative_to(ROOT)),
        "file_type": path.suffix.lstrip("."),
        "dataset_type": classify_dataset(path),
        "ticker": infer_ticker(path),
        "rows": rows,
        "columns": cols,
        "first_date": first_date,
        "last_date": last_date,
        "size_bytes": path.stat().st_size,
        "main_columns": columns,
        "status": status,
    }


def expected_missing_plan(inventory: pd.DataFrame) -> pd.DataFrame:
    existing = set(inventory["dataset_type"].astype(str))
    plan = []
    expected = {
        "market_benchmarks": "DATI_AGGIUNTIVI/market/*/*.parquet",
        "sector_etfs": "DATI_AGGIUNTIVI/sectors/etfs/*.parquet",
        "macro_fred": "DATI_AGGIUNTIVI/macro/fred/*.parquet",
        "treasury_rates": "DATI_AGGIUNTIVI/macro/treasury/treasury_yield_curve.parquet",
        "earnings_dates": "DATI_AGGIUNTIVI/earnings/*.parquet",
        "sec_companyfacts": "DATI_AGGIUNTIVI/sec/companyfacts/*.json",
        "sec_submissions": "DATI_AGGIUNTIVI/sec/submissions/*.json",
        "market_breadth": "DATI_AGGIUNTIVI/breadth/market_breadth_daily.parquet",
    }
    for group, target in expected.items():
        found = list(ROOT.glob(target))
        status = "OK" if found else "MISSING"
        plan.append({"dataset_group": group, "target": target, "existing_files": len(found), "status": status})
    if "price_history" not in existing:
        plan.append({"dataset_group": "source_equity_history", "target": "AZIONI/<ticker>/history.parquet", "existing_files": 0, "status": "MISSING"})
    return pd.DataFrame(plan)


def main() -> None:
    ensure_dirs()
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in {".venv", ".git", "__pycache__"}]
        for filename in filenames:
            path = Path(dirpath) / filename
            if path.suffix.lower() in DATA_EXTS:
                files.append(path)
    records = [read_profile(p) for p in sorted(files)]
    inventory = pd.DataFrame(records)
    out_dir = ROOT / "data_inventory"
    out_dir.mkdir(exist_ok=True)
    inventory.to_csv(out_dir / "existing_data_inventory.csv", index=False)
    plan = expected_missing_plan(inventory)
    plan.to_csv(out_dir / "missing_data_plan.csv", index=False)
    summary = [
        "# Data Audit Summary",
        "",
        f"- Files scanned: {len(inventory)}",
        f"- Tickers in AZIONI: {inventory['ticker'].replace('', pd.NA).dropna().nunique() if not inventory.empty else 0}",
        f"- Total size MB: {inventory['size_bytes'].sum() / 1024 / 1024:.2f}",
        "",
        "## Dataset Counts",
        simple_markdown_table(inventory["dataset_type"].value_counts().rename_axis("dataset_type").reset_index(name="count")) if not inventory.empty else "No data files found.",
        "",
        "## Missing Data Plan",
        simple_markdown_table(plan),
    ]
    (out_dir / "data_audit_summary.md").write_text("\n".join(summary), encoding="utf-8")
    print(f"Audit written to {out_dir}")


if __name__ == "__main__":
    main()
