#!/usr/bin/env python3
from __future__ import annotations

import pandas as pd

from download_utils import DATA_ROOT, atomic_write_parquet, date_range_from_df, log_event, parse_common_args, update_manifest, utc_now_iso

TREASURY_SERIES = ["DGS1", "DGS2", "DGS5", "DGS10", "DGS30", "T10Y2Y", "T10Y3M"]


def run(start_date: str = "2000-01-01", end_date: str | None = None, force: bool = False, dry_run: bool = False, limit: int = 0) -> None:
    out = DATA_ROOT / "macro" / "treasury" / "treasury_yield_curve.parquet"
    if out.exists() and not force:
        df = pd.read_parquet(out)
        first, last = date_range_from_df(df)
        update_manifest({
            "dataset_group": "treasury_rates", "symbol": "treasury_yield_curve", "source": "fred_files",
            "start_date": start_date, "end_date": end_date or "auto_today", "status": "skipped", "rows": len(df),
            "first_date": first, "last_date": last, "file_path": str(out), "attempts": 0,
            "downloaded_at": utc_now_iso(), "skipped_reason": "existing",
        })
        log_event("SKIP treasury combined: existing", "treasury.log")
        return
    if dry_run:
        log_event(f"DRY-RUN would build treasury combined -> {out}", "treasury.log")
        return
    merged = None
    missing = []
    for sid in TREASURY_SERIES:
        path = DATA_ROOT / "macro" / "fred" / f"{sid}.parquet"
        if not path.exists():
            missing.append(sid)
            continue
        df = pd.read_parquet(path)[["Date", "value"]].rename(columns={"value": sid})
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce").dt.date.astype(str)
        merged = df if merged is None else merged.merge(df, on="Date", how="outer")
    if merged is None or merged.empty:
        update_manifest({
            "dataset_group": "treasury_rates", "symbol": "treasury_yield_curve", "source": "fred_files",
            "start_date": start_date, "end_date": end_date or "auto_today", "status": "failed", "rows": 0,
            "file_path": str(out), "attempts": 0, "last_error": "missing FRED treasury source files",
            "downloaded_at": utc_now_iso(), "skipped_reason": ",".join(missing),
        })
        log_event("FAILED treasury combined: no source FRED treasury files", "treasury.log", "ERROR")
        return
    merged = merged.sort_values("Date").reset_index(drop=True)
    merged["source"] = "fred"
    merged["built_at"] = utc_now_iso()
    atomic_write_parquet(merged, out)
    first, last = date_range_from_df(merged)
    update_manifest({
        "dataset_group": "treasury_rates", "symbol": "treasury_yield_curve", "source": "fred_files",
        "start_date": start_date, "end_date": end_date or "auto_today", "status": "success", "rows": len(merged),
        "first_date": first, "last_date": last, "file_path": str(out), "attempts": 0,
        "last_error": "", "downloaded_at": utc_now_iso(), "skipped_reason": f"missing:{','.join(missing)}" if missing else "",
    })
    log_event(f"OK treasury combined: {len(merged)} rows {first}->{last}", "treasury.log")


def main() -> None:
    parser = parse_common_args("Build combined treasury yield curve from FRED files")
    args = parser.parse_args()
    run(args.start_date, args.end_date, args.force, args.dry_run, args.limit)


if __name__ == "__main__":
    main()
