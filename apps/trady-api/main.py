"""
Trady API — backend FastAPI in SOLA LETTURA per la dashboard Trady.

Endpoint:
  GET /health           -> stato del servizio
  GET /broker/snapshot  -> saldo/metriche IBKR paper (shape stabile: ready|stale|
                           disconnected|error). Mai un connect bloccante: legge lo
                           stato del poller resiliente -> non crasha mai.

NON esiste alcun endpoint di trading: nessun ordine, BUY/SELL, strategia o live.
Gira in LOCALE (127.0.0.1:8000) dietro il rewrite di Next.
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

from fastapi import FastAPI

import ibkr_client


@asynccontextmanager
async def lifespan(app: "FastAPI"):
    # avvia il poller resiliente verso IB Gateway (retry automatico in background)
    ibkr_client.poller.start()
    yield
    ibkr_client.poller.stop()


app = FastAPI(title="Trady API", version="0.2.0", description="Read-only IBKR paper bridge", lifespan=lifespan)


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
    # immediato, non bloccante: legge lo stato del poller (live o ultimo dato stale)
    return ibkr_client.poller.get_snapshot()
