#!/usr/bin/env python3
from __future__ import annotations

import argparse
from functools import reduce

import pandas as pd

from test10_config import TEST_ROOT
from ticker_download_utils import atomic_write_parquet, date_range, ensure_test10_dirs, record_result, utc_now_iso


SERIES = ["DGS1", "DGS2", "DGS5", "DGS10", "DGS30", "T10Y2Y", "T10Y3M"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    ensure_test10_dirs()
    out_path = TEST_ROOT / "raw" / "macro" / "treasury" / "treasury_yield_curve.parquet"
    if args.dry_run:
        print(f"DRY_RUN treasury -> {out_path}")
        return 0
    frames = []
    missing = []
    for sid in SERIES:
        path = TEST_ROOT / "raw" / "macro" / "fred" / f"{sid}.parquet"
        if not path.exists():
            missing.append(sid)
            continue
        df = pd.read_parquet(path)[["Date", "value"]].rename(columns={"value": sid})
        frames.append(df)
    if not frames:
        record_result("macro_treasury", "treasury_yield_curve", "FRED", out_path, "failed", error=f"missing {','.join(SERIES)}", start_date=args.start_date)
        raise SystemExit("Nessuna serie treasury FRED trovata.")
    merged = reduce(lambda a, b: pd.merge(a, b, on="Date", how="outer"), frames).sort_values("Date")
    merged["source"] = "FRED"
    merged["built_at"] = utc_now_iso()
    atomic_write_parquet(merged, out_path)
    first, last = date_range(merged)
    status = "warning" if missing else "success"
    record_result("macro_treasury", "treasury_yield_curve", "FRED", out_path, status, len(merged), first, last, error=f"missing:{','.join(missing)}" if missing else "", start_date=args.start_date)
    print(f"treasury rows={len(merged)} missing={','.join(missing) if missing else 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
