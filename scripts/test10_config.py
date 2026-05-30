#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TEST_ROOT = ROOT / "TEST_10_TICKER"
CONFIG_PATH = ROOT / "config" / "test10_data_config.json"
DEFAULT_TICKERS = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "JPM", "XOM", "UNH", "TSLA"]


def load_test10_config() -> dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {"start_date": "2000-01-01", "test_tickers": DEFAULT_TICKERS}


def parse_tickers(value: str | None = None) -> list[str]:
    if value:
        return [t.strip().upper() for t in value.split(",") if t.strip()]
    return [t.upper() for t in load_test10_config().get("test_tickers", DEFAULT_TICKERS)]


def test10_dirs() -> list[Path]:
    tickers = load_test10_config().get("test_tickers", DEFAULT_TICKERS)
    dirs = [
        TEST_ROOT / "raw" / "equities",
        TEST_ROOT / "raw" / "market" / "benchmarks",
        TEST_ROOT / "raw" / "market" / "indices",
        TEST_ROOT / "raw" / "market" / "volatility",
        TEST_ROOT / "raw" / "market" / "bonds",
        TEST_ROOT / "raw" / "market" / "commodities",
        TEST_ROOT / "raw" / "sectors" / "etfs",
        TEST_ROOT / "raw" / "macro" / "fred",
        TEST_ROOT / "raw" / "macro" / "treasury",
        TEST_ROOT / "raw" / "earnings",
        TEST_ROOT / "raw" / "sec" / "submissions",
        TEST_ROOT / "raw" / "sec" / "companyfacts",
        TEST_ROOT / "raw" / "breadth",
        TEST_ROOT / "processed",
        TEST_ROOT / "features",
        TEST_ROOT / "targets",
        TEST_ROOT / "ml_ready",
        TEST_ROOT / "manifests",
        TEST_ROOT / "logs",
        TEST_ROOT / "reports",
    ]
    dirs.extend(TEST_ROOT / "raw" / "equities" / t for t in tickers)
    return dirs


SECTOR_ETF_BY_TICKER = {
    "AAPL": "XLK",
    "MSFT": "XLK",
    "NVDA": "XLK",
    "AMZN": "XLY",
    "GOOGL": "XLC",
    "META": "XLC",
    "JPM": "XLF",
    "XOM": "XLE",
    "UNH": "XLV",
    "TSLA": "XLY",
}
