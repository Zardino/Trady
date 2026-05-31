from __future__ import annotations

from typing import Any

from fastapi import APIRouter

import ibkr_client
from schemas import BrokerSnapshot

router = APIRouter(prefix="/broker", tags=["broker"])


@router.get("/snapshot", response_model=BrokerSnapshot)
async def broker_snapshot() -> dict[str, Any]:
    # immediato, non bloccante: legge lo stato del poller (live o ultimo dato stale).
    # La forma è identica al contratto storico (validata da BrokerSnapshot).
    return ibkr_client.poller.get_snapshot()
