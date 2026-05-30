"""
Trady API — backend FastAPI in SOLA LETTURA per la dashboard Trady.

Endpoint:
  GET /health           -> stato del servizio
  GET /broker/snapshot  -> saldo/metriche IBKR paper (shape stabile anche se disconnesso)

NON esiste alcun endpoint di trading: nessun ordine, BUY/SELL, strategia o trading live.
Pensato per girare in LOCALE (127.0.0.1:8000) dietro il rewrite di Next.
"""
from __future__ import annotations

import asyncio
import os
import time
from datetime import datetime, timezone

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

from fastapi import FastAPI

import ibkr_client

app = FastAPI(title="Trady API", version="0.1.0", description="Read-only IBKR paper bridge")

_CACHE_TTL = float(os.getenv("SNAPSHOT_CACHE_TTL", "5"))
_cache: dict[str, object] = {"ts": 0.0, "data": None}


@app.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "trady-api",
        "mode": "read-only",
        "time": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/broker/snapshot")
async def broker_snapshot():
    """Snapshot IBKR paper. Una piccola cache TTL evita di martellare il gateway
    quando la dashboard fa polling. Sola lettura."""
    now = time.monotonic()
    data = _cache.get("data")
    if data is not None and (now - float(_cache["ts"])) < _CACHE_TTL:
        return data
    data = await asyncio.to_thread(ibkr_client.get_snapshot_sync)
    _cache["data"] = data
    _cache["ts"] = now
    return data
