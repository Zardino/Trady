#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from download_utils import DATA_ROOT, DEFAULT_MANIFEST, atomic_write_parquet, date_range_from_df, ensure_dirs


def simple_markdown_table(df: pd.DataFrame) -> str:
    if df.empty:
        return "No rows."
    text_df = df.astype(str)
    headers = list(text_df.columns)
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in text_df.values.tolist():
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def validate_file(path: Path) -> dict[str, object]:
    rec = {
        "path": str(path),
        "status": "OK",
        "rows": 0,
        "columns": 0,
        "first_date": "",
        "last_date": "",
        "duplicates": "",
        "future_dates": "",
        "issues": "",
    }
    issues = []
    try:
        if path.suffix == ".parquet":
            df = pd.read_parquet(path)
            rec["rows"] = len(df)
            rec["columns"] = len(df.columns)
            first, last = date_range_from_df(df)
            rec["first_date"] = first
            rec["last_date"] = last
            if "Date" in df.columns:
                dt = pd.to_datetime(df["Date"], errors="coerce", utc=True)
                rec["future_dates"] = int((dt > pd.Timestamp.now(tz="UTC")).sum())
                if rec["future_dates"]:
                    issues.append("future_dates")
                rec["duplicates"] = int(df.duplicated(["Date"]).sum()) if "symbol" not in df.columns else int(df.duplicated(["symbol", "Date"]).sum())
                if rec["duplicates"]:
                    issues.append("duplicates")
            for col in ["Open", "High", "Low", "Close", "Adj Close"]:
                if col in df.columns and (pd.to_numeric(df[col], errors="coerce") < 0).any():
                    issues.append(f"negative_{col}")
            if "Volume" in df.columns and (pd.to_numeric(df["Volume"], errors="coerce") < 0).any():
                issues.append("negative_volume")
        elif path.suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            rec["rows"] = len(data) if isinstance(data, list) else 1
            rec["columns"] = len(data) if isinstance(data, dict) else 0
    except Exception as exc:
        rec["status"] = "ERROR"
        issues.append(f"{type(exc).__name__}: {exc}")
    if issues and rec["status"] == "OK":
        rec["status"] = "WARNING"
    rec["issues"] = "; ".join(map(str, issues))
    return rec


def main() -> None:
    ensure_dirs()
    report_dir = DATA_ROOT / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    files = [p for p in DATA_ROOT.rglob("*") if p.suffix in {".parquet", ".json", ".csv"} and "reports" not in p.parts]
    records = [validate_file(p) for p in sorted(files)]
    df = pd.DataFrame(records)
    df.to_csv(report_dir / "additional_data_validation_report.csv", index=False)
    manifest_msg = "manifest missing"
    if DEFAULT_MANIFEST.exists():
        manifest = pd.read_csv(DEFAULT_MANIFEST)
        manifest_msg = f"manifest rows: {len(manifest)}, failed: {int((manifest['status'] == 'failed').sum()) if 'status' in manifest else 'n/a'}"
    summary = [
        "# Additional Data Validation Summary",
        "",
        f"- Files checked: {len(df)}",
        f"- OK: {int((df['status'] == 'OK').sum()) if not df.empty else 0}",
        f"- WARNING: {int((df['status'] == 'WARNING').sum()) if not df.empty else 0}",
        f"- ERROR: {int((df['status'] == 'ERROR').sum()) if not df.empty else 0}",
        f"- Manifest: {manifest_msg}",
        "",
        "## Issues By File",
        simple_markdown_table(df[df["status"] != "OK"]) if not df.empty and (df["status"] != "OK").any() else "No issues detected.",
    ]
    (report_dir / "additional_data_validation_summary.md").write_text("\n".join(summary), encoding="utf-8")
    print(f"Validation written to {report_dir}")


if __name__ == "__main__":
    main()
