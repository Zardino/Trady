"""
Trady API — backend FastAPI in SOLA LETTURA per la dashboard Trady.

Endpoint (definiti nei router/):
  GET /health           -> stato del servizio
  GET /broker/snapshot  -> saldo/metriche IBKR paper (shape stabile: ready|stale|
                           disconnected|error). Mai un connect bloccante: legge lo
                           stato del poller resiliente -> non crasha mai.

NON esiste alcun endpoint di trading: nessun ordine, BUY/SELL, strategia o live.
Gira in LOCALE (127.0.0.1:8000) dietro il rewrite di Next. Entrypoint: `main:app`.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import config  # noqa: F401  (import per side-effect: carica .env e costruisce settings)
import ibkr_client
from fastapi import FastAPI
from routers.broker import router as broker_router
from routers.health import router as health_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


@asynccontextmanager
async def lifespan(app: "FastAPI"):
    # avvia il poller resiliente verso IB Gateway (retry automatico in background)
    ibkr_client.poller.start()
    yield
    ibkr_client.poller.stop()


app = FastAPI(title="Trady API", version="0.2.0", description="Read-only IBKR paper bridge", lifespan=lifespan)

app.include_router(health_router)
app.include_router(broker_router)
