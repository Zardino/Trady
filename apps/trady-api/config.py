"""Configurazione centralizzata della Trady API.

Fonte UNICA per i parametri di connessione a IB Gateway, letti da ambiente
(.env caricato qui all'import). Sostituisce gli os.getenv sparsi in ibkr_client.
Nessun segreto qui dentro: solo host/porta/clientId/account/timeouts.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

try:  # carica .env (se presente) PRIMA di leggere le variabili
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - dotenv opzionale
    pass


@dataclass(frozen=True)
class Settings:
    ibkr_host: str
    ibkr_port: int
    ibkr_client_id: int
    ibkr_account_id: str
    ibkr_connect_timeout: float
    poll_interval: float


def load_settings() -> Settings:
    return Settings(
        ibkr_host=os.getenv("IBKR_HOST", "127.0.0.1"),
        ibkr_port=int(os.getenv("IBKR_PORT", "4002")),
        ibkr_client_id=int(os.getenv("IBKR_CLIENT_ID", "11")),
        ibkr_account_id=os.getenv("IBKR_ACCOUNT_ID", "DUN049578"),
        ibkr_connect_timeout=float(os.getenv("IBKR_CONNECT_TIMEOUT", "4")),
        poll_interval=float(os.getenv("POLL_INTERVAL", "5")),
    )


settings = load_settings()
