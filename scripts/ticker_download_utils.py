#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import random
import re
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import pandas as pd

from test10_config import ROOT, TEST_ROOT, test10_dirs

MANIFEST_COLUMNS = [
    "dataset_group", "symbol", "source", "start_date", "end_date", "status",
    "rows", "first_date", "last_date", "file_path", "attempts", "last_error",
    "downloaded_at", "skipped_reason",
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_env() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def ensure_test10_dirs() -> None:
    for d in test10_dirs():
        d.mkdir(parents=True, exist_ok=True)


def normalize_symbol(symbol: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", symbol.replace("^", "IDX_"))


def sanitize_error(message: str) -> str:
    return re.sub(r"(api_key=)[^&\s)]+", r"\1***", str(message))


def log_event(message: str, name: str = "test10.log", level: str = "INFO") -> None:
    ensure_test10_dirs()
    line = f"{utc_now_iso()} [{level}] {message}"
    with (TEST_ROOT / "logs" / name).open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line)


def atomic_write_parquet(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    out.columns = [str(c) for c in out.columns]
    with tempfile.NamedTemporaryFile(delete=False, suffix=".parquet", dir=str(path.parent)) as tmp:
        tmp_path = Path(tmp.name)
    try:
        out.to_parquet(tmp_path, index=False)
        tmp_path.replace(path)
    finally:
        tmp_path.unlink(missing_ok=True)


def atomic_write_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json", dir=str(path.parent), mode="w", encoding="utf-8") as tmp:
        json.dump(data, tmp, indent=2, sort_keys=True)
        tmp_path = Path(tmp.name)
    try:
        tmp_path.replace(path)
    finally:
        tmp_path.unlink(missing_ok=True)


def date_range(df: pd.DataFrame, column: str = "Date") -> tuple[str, str]:
    if df.empty or column not in df.columns:
        return "", ""
    dt = pd.to_datetime(df[column], errors="coerce", utc=True)
    if not dt.notna().any():
        return "", ""
    return dt.min().date().isoformat(), dt.max().date().isoformat()


def normalize_manifest(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in MANIFEST_COLUMNS:
        if col not in out.columns:
            out[col] = ""
    out = out[MANIFEST_COLUMNS]
    for col in ["dataset_group", "symbol", "source", "start_date", "end_date", "status", "first_date", "last_date", "file_path", "last_error", "downloaded_at", "skipped_reason"]:
        out[col] = out[col].fillna("").astype(str)
    out["rows"] = pd.to_numeric(out["rows"].replace("", 0), errors="coerce").fillna(0).astype("int64")
    out["attempts"] = pd.to_numeric(out["attempts"].replace("", 0), errors="coerce").fillna(0).astype("int64")
    return out


def manifest_path() -> Path:
    return TEST_ROOT / "manifests" / "download_manifest.csv"


def load_manifest() -> pd.DataFrame:
    ensure_test10_dirs()
    path = manifest_path()
    if path.exists():
        return normalize_manifest(pd.read_csv(path))
    return pd.DataFrame(columns=MANIFEST_COLUMNS)


def save_manifest(df: pd.DataFrame) -> None:
    ensure_test10_dirs()
    out = normalize_manifest(df)
    out.to_csv(manifest_path(), index=False)
    out.to_parquet(TEST_ROOT / "manifests" / "download_manifest.parquet", index=False)


def update_manifest(record: dict[str, Any]) -> None:
    df = load_manifest()
    clean = normalize_manifest(pd.DataFrame([{c: record.get(c, "") for c in MANIFEST_COLUMNS}])).iloc[0].to_dict()
    mask = (
        (df["dataset_group"].astype(str) == str(clean["dataset_group"]))
        & (df["symbol"].astype(str) == str(clean["symbol"]))
        & (df["file_path"].astype(str) == str(clean["file_path"]))
    )
    if mask.any():
        for col in MANIFEST_COLUMNS:
            df.loc[mask, col] = clean[col]
    else:
        df = pd.concat([df, pd.DataFrame([clean])], ignore_index=True)
    save_manifest(df)


def retry(fn: Callable[[], Any], max_retries: int = 5, base_sleep: float = 1.0, backoff: float = 2.0, cooldown: float = 60.0) -> tuple[Any, int, str]:
    last = ""
    for attempt in range(1, max_retries + 1):
        try:
            return fn(), attempt, ""
        except Exception as exc:
            last = sanitize_error(f"{type(exc).__name__}: {exc}")
            text = last.lower()
            if "429" in text or "rate" in text:
                time.sleep(cooldown)
            elif attempt < max_retries:
                time.sleep(base_sleep * (backoff ** (attempt - 1)) + random.uniform(0, 1))
    return None, max_retries, last


class RateLimiter:
    def __init__(self, seconds: float = 1.0) -> None:
        self.seconds = seconds
        self.last = 0.0

    def wait(self) -> None:
        delay = max(0.0, self.seconds - (time.monotonic() - self.last))
        if delay:
            time.sleep(delay)
        self.last = time.monotonic()


def should_skip(path: Path, force: bool = False) -> tuple[bool, str, int, str, str]:
    if force:
        return False, "force", 0, "", ""
    if not path.exists() or path.stat().st_size == 0:
        return False, "missing", 0, "", ""
    try:
        if path.suffix == ".parquet":
            df = pd.read_parquet(path)
            first, last = date_range(df, "Date" if "Date" in df.columns else df.columns[0])
            return True, "existing", len(df), first, last
        if path.suffix == ".json":
            return True, "existing_json", 1, "", ""
    except Exception as exc:
        return False, f"read_error:{exc}", 0, "", ""
    return True, "existing", 0, "", ""


def record_result(group: str, symbol: str, source: str, path: Path, status: str, rows: int = 0, first: str = "", last: str = "", attempts: int = 0, error: str = "", skipped_reason: str = "", start_date: str = "2000-01-01") -> None:
    update_manifest({
        "dataset_group": group, "symbol": symbol, "source": source, "start_date": start_date,
        "end_date": "auto_today", "status": status, "rows": rows, "first_date": first,
        "last_date": last, "file_path": str(path), "attempts": attempts,
        "last_error": sanitize_error(error), "downloaded_at": utc_now_iso(), "skipped_reason": skipped_reason,
    })


def move_to_backup(path: Path, backup_root: Path) -> Path:
    target = backup_root / path.relative_to(ROOT)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), str(target))
    return target
