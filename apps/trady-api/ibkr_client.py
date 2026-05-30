"""
Trady API — connettore IBKR in SOLA LETTURA (paper).

Vincoli di progetto (rispettati qui):
- Solo IBKR Paper.
- Sola lettura: nessun ordine, nessun BUY/SELL, nessuna strategia, nessun trading live.
- Connessione al gateway LOCALE (default 127.0.0.1:4002) con readonly=True
  (l'API IBKR rifiuta qualsiasi invio d'ordine quando readonly=True).
- NESSUNA credenziale qui: il login al gateway avviene nell'UI di IB Gateway (via noVNC),
  non in questo processo.
"""
from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _empty_metrics() -> dict[str, Any]:
    return {
        "net_liquidation": None,
        "total_cash": None,
        "buying_power": None,
        "unrealized_pnl": None,
        "realized_pnl": None,
        "gross_position_value": None,
        "exposure_pct": None,
        "leverage": None,
    }


def disconnected_snapshot(status: str = "disconnected", account_id: str | None = None) -> dict[str, Any]:
    return {
        "status": status,
        "account_id": account_id or os.getenv("IBKR_ACCOUNT_ID", "DUN049578"),
        "currency": None,
        "metrics": _empty_metrics(),
        "positions": [],
        "updated_at": _now(),
    }


def get_snapshot_sync() -> dict[str, Any]:
    """Connessione one-shot al gateway, lettura account summary + posizioni, disconnessione.
    Non viene MAI inviato alcun ordine. Su qualsiasi errore -> stato disconnected/error,
    sempre con shape JSON stabile."""
    host = os.getenv("IBKR_HOST", "127.0.0.1")
    port = int(os.getenv("IBKR_PORT", "4002"))
    client_id = int(os.getenv("IBKR_CLIENT_ID", "11"))
    account_id = os.getenv("IBKR_ACCOUNT_ID", "DUN049578")
    timeout = float(os.getenv("IBKR_CONNECT_TIMEOUT", "4"))

    # IMPORTANTE: ib_insync/eventkit chiamano get_event_loop() AL MOMENTO
    # DELL'IMPORT, quindi serve un event loop nel thread PRIMA di importarli.
    # Usiamo un SelectorEventLoop standard (NON uvloop, incompatibile con il
    # nest_asyncio di ib_insync). Giriamo in un worker thread separato
    # dall'event loop di FastAPI.
    loop = asyncio.SelectorEventLoop()
    asyncio.set_event_loop(loop)

    try:
        from ib_insync import IB
    except Exception:
        try:
            loop.close()
        except Exception:
            pass
        return disconnected_snapshot("error", account_id)

    ib = IB()
    try:
        try:
            ib.connect(host, port, clientId=client_id, timeout=timeout, readonly=True)
        except (ConnectionRefusedError, OSError, asyncio.TimeoutError, TimeoutError):
            # gateway spento / non in ascolto / non loggato: non è un vero errore
            return disconnected_snapshot("disconnected", account_id)

        account = account_id or (ib.managedAccounts() or [""])[0] or ""
        rows = ib.accountSummary(account)
        tags: dict[str, str] = {}
        currency: str | None = None
        for r in rows:
            tags[r.tag] = r.value
            if r.currency and r.currency not in ("", "BASE"):
                currency = r.currency

        net_liq = _to_float(tags.get("NetLiquidation"))
        gross = _to_float(tags.get("GrossPositionValue"))
        leverage = _to_float(tags.get("Leverage-S"))
        if leverage is None and net_liq and gross is not None:
            leverage = round(gross / net_liq, 2)

        metrics = {
            "net_liquidation": net_liq,
            "total_cash": _to_float(tags.get("TotalCashValue")),
            "buying_power": _to_float(tags.get("BuyingPower")),
            "unrealized_pnl": _to_float(tags.get("UnrealizedPnL")),
            "realized_pnl": _to_float(tags.get("RealizedPnL")),
            "gross_position_value": gross,
            "exposure_pct": (round(gross / net_liq * 100, 2) if net_liq and gross is not None else None),
            "leverage": leverage,
        }

        positions: list[dict[str, Any]] = []
        try:
            for p in ib.positions(account):
                positions.append({
                    "symbol": getattr(p.contract, "symbol", None),
                    "quantity": _to_float(p.position),
                    "avg_cost": _to_float(p.avgCost),
                })
        except Exception:
            positions = []

        return {
            "status": "ready",
            "account_id": account or account_id,
            "currency": currency,
            "metrics": metrics,
            "positions": positions,
            "updated_at": _now(),
        }
    except Exception:
        return disconnected_snapshot("error", account_id)
    finally:
        try:
            ib.disconnect()
        except Exception:
            pass
        try:
            loop.close()
        except Exception:
            pass
