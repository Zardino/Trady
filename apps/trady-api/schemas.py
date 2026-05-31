"""Schemi Pydantic delle risposte della Trady API.

Documentano e validano il CONTRATTO consumato dal frontend. La forma rispecchia
esattamente i dict prodotti da GatewayPoller.get_snapshot() — stesse chiavi, stessi
nomi, stessi tipi e stessi valori di fallback quando IBKR è assente.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    service: str
    mode: str
    time: str


class BrokerMetrics(BaseModel):
    net_liquidation: Optional[float] = None
    total_cash: Optional[float] = None
    buying_power: Optional[float] = None
    unrealized_pnl: Optional[float] = None
    realized_pnl: Optional[float] = None
    gross_position_value: Optional[float] = None
    exposure_pct: Optional[float] = None
    leverage: Optional[float] = None


class Position(BaseModel):
    symbol: Optional[str] = None
    quantity: Optional[float] = None
    avg_cost: Optional[float] = None


class BrokerSnapshot(BaseModel):
    status: str
    stale: bool
    account_id: Optional[str] = None
    currency: Optional[str] = None
    metrics: BrokerMetrics
    positions: list[Position]
    updated_at: str
    last_update_age_seconds: Optional[float] = None
