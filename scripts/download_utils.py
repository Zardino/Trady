#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import random
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT / "DATI_AGGIUNTIVI"
MANIFEST_DIR = DATA_ROOT / "manifests"
LOG_DIR = DATA_ROOT / "logs"
DEFAULT_MANIFEST = MANIFEST_DIR / "download_manifest.csv"
DEFAULT_MANIFEST_PARQUET = MANIFEST_DIR / "download_manifest.parquet"

MANIFEST_COLUMNS = [
    "dataset_group",
    "symbol",
    "source",
    "start_date",
    "end_date",
    "status",
    "rows",
    "first_date",
    "last_date",
    "file_path",
    "attempts",
    "last_error",
    "downloaded_at",
    "skipped_reason",
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_env_file(path: Path | None = None) -> None:
    env_path = path or (ROOT / ".env")
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_config(path: Path | None = None) -> dict[str, Any]:
    config_path = path or (ROOT / "config" / "data_sources_config.json")
    if not config_path.exists():
        return {}
    return json.loads(config_path.read_text(encoding="utf-8"))


def ensure_dirs() -> None:
    for p in [
        DATA_ROOT / "market" / "benchmarks",
        DATA_ROOT / "market" / "indices",
        DATA_ROOT / "market" / "volatility",
        DATA_ROOT / "market" / "bonds",
        DATA_ROOT / "market" / "commodities",
        DATA_ROOT / "sectors" / "etfs",
        DATA_ROOT / "macro" / "fred",
        DATA_ROOT / "macro" / "treasury",
        DATA_ROOT / "earnings",
        DATA_ROOT / "sec" / "companyfacts",
        DATA_ROOT / "sec" / "submissions",
        DATA_ROOT / "breadth",
        DATA_ROOT / "logs",
        DATA_ROOT / "manifests",
        DATA_ROOT / "dashboard",
        DATA_ROOT / "cache",
        DATA_ROOT / "failed",
        DATA_ROOT / "reports",
        ROOT / "data_inventory",
    ]:
        p.mkdir(parents=True, exist_ok=True)


def normalize_symbol_for_filename(symbol: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", symbol.replace("^", "IDX_"))


def safe_sleep_with_jitter(
    min_sleep_seconds: float = 1.0,
    max_sleep_seconds: float = 5.0,
    jitter_seconds: float = 1.5,
) -> float:
    base = random.uniform(min_sleep_seconds, max_sleep_seconds)
    delay = max(0.0, base + random.uniform(0.0, jitter_seconds))
    time.sleep(delay)
    return delay


class RateLimiter:
    def __init__(self, max_requests_per_minute: int = 30, min_interval_seconds: float | None = None) -> None:
        self.max_requests_per_minute = max(1, max_requests_per_minute)
        self.min_interval_seconds = min_interval_seconds or 60.0 / self.max_requests_per_minute
        self._last_request = 0.0

    def wait(self) -> float:
        now = time.monotonic()
        elapsed = now - self._last_request
        delay = max(0.0, self.min_interval_seconds - elapsed)
        if delay:
            time.sleep(delay)
        self._last_request = time.monotonic()
        return delay


def retry_with_backoff(
    fn: Callable[[], Any],
    max_retries: int = 5,
    backoff_multiplier: float = 2.0,
    base_sleep: float = 1.0,
    cooldown_after_errors: float = 60.0,
    retry_exceptions: tuple[type[BaseException], ...] = (Exception,),
) -> tuple[Any, int, str]:
    last_error = ""
    for attempt in range(1, max_retries + 1):
        try:
            return fn(), attempt, ""
        except retry_exceptions as exc:
            last_error = sanitize_error_message(f"{type(exc).__name__}: {exc}")
            text = str(exc).lower()
            if "429" in text or "too many requests" in text or "rate" in text:
                time.sleep(cooldown_after_errors)
            if attempt < max_retries:
                time.sleep(base_sleep * (backoff_multiplier ** (attempt - 1)) + random.uniform(0, 1.0))
    return None, max_retries, last_error


def sanitize_error_message(message: str) -> str:
    return re.sub(r"(api_key=)[^&\\s)]+", r"\1***", message)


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
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def atomic_write_json(obj: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json", dir=str(path.parent), mode="w", encoding="utf-8") as tmp:
        json.dump(obj, tmp, indent=2, sort_keys=True)
        tmp_path = Path(tmp.name)
    try:
        tmp_path.replace(path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def load_manifest(path: Path = DEFAULT_MANIFEST) -> pd.DataFrame:
    ensure_dirs()
    if path.exists():
        df = pd.read_csv(path)
        for col in MANIFEST_COLUMNS:
            if col not in df.columns:
                df[col] = ""
        return normalize_manifest_dataframe(df)
    return pd.DataFrame(columns=MANIFEST_COLUMNS)


def normalize_manifest_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in MANIFEST_COLUMNS:
        if col not in out.columns:
            out[col] = ""
    out = out[MANIFEST_COLUMNS]

    string_cols = [
        "dataset_group",
        "symbol",
        "source",
        "start_date",
        "end_date",
        "status",
        "first_date",
        "last_date",
        "file_path",
        "last_error",
        "downloaded_at",
        "skipped_reason",
    ]
    for col in string_cols:
        out[col] = out[col].fillna("").astype(str)

    out["attempts"] = pd.to_numeric(out["attempts"].replace("", 0), errors="coerce").fillna(0).astype("int64")
    out["rows"] = pd.to_numeric(out["rows"].replace("", 0), errors="coerce").fillna(0).astype("int64")
    return out


def save_manifest(df: pd.DataFrame, path: Path = DEFAULT_MANIFEST) -> None:
    ensure_dirs()
    out = normalize_manifest_dataframe(df)
    out.to_csv(path, index=False)
    out.to_parquet(DEFAULT_MANIFEST_PARQUET, index=False)


def update_manifest(record: dict[str, Any], path: Path = DEFAULT_MANIFEST) -> None:
    df = load_manifest(path)
    clean_df = normalize_manifest_dataframe(pd.DataFrame([{col: record.get(col, "") for col in MANIFEST_COLUMNS}]))
    clean = clean_df.iloc[0].to_dict()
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
    save_manifest(df, path)


def date_range_from_df(df: pd.DataFrame, date_col: str = "Date") -> tuple[str, str]:
    if df.empty:
        return "", ""
    if date_col not in df.columns and "index" in df.columns:
        date_col = "index"
    if date_col not in df.columns:
        return "", ""
    dt = pd.to_datetime(df[date_col], errors="coerce", utc=True)
    if not dt.notna().any():
        return "", ""
    return dt.min().date().isoformat(), dt.max().date().isoformat()


def should_skip_existing_file(
    path: Path,
    expected_start_date: str = "2000-01-01",
    force: bool = False,
    min_rows: int = 1,
) -> tuple[bool, str, int, str, str]:
    if force:
        return False, "force", 0, "", ""
    if not path.exists() or path.stat().st_size == 0:
        return False, "missing", 0, "", ""
    try:
        if path.suffix == ".parquet":
            df = pd.read_parquet(path)
            first, last = date_range_from_df(df)
            if len(df) < min_rows:
                return False, "too_few_rows", len(df), first, last
            if first and first > expected_start_date:
                return True, f"existing_partial_starts_{first}", len(df), first, last
            return True, "complete_or_available_history", len(df), first, last
        if path.suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            rows = len(data) if isinstance(data, list) else 1
            return rows >= min_rows, "existing_json", rows, "", ""
    except Exception as exc:
        return False, f"read_error:{exc}", 0, "", ""
    return True, "existing", 0, "", ""


def log_event(message: str, log_name: str = "download.log", level: str = "INFO") -> None:
    ensure_dirs()
    line = f"{utc_now_iso()} [{level}] {message}"
    with (LOG_DIR / log_name).open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line)


def project_tickers() -> list[str]:
    base = ROOT / "AZIONI"
    if not base.exists():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir())


def parse_common_args(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--start-date", default="2000-01-01")
    parser.add_argument("--end-date", default=None)
    parser.add_argument("--resume", action="store_true", default=True)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--max-workers", type=int, default=1)
    return parser
