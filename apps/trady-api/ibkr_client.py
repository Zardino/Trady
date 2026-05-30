"""
Trady API — connettore IBKR in SOLA LETTURA (paper) con poller resiliente.

Vincoli di progetto:
- Solo IBKR Paper. Sola lettura: connect(readonly=True). Nessun ordine/BUY/SELL/strategia.
- Il login al gateway avviene nell'UI di IB Gateway (noVNC), MAI in questo processo.

Resilienza:
- Un thread `GatewayPoller` mantiene una connessione persistente al gateway, con
  retry automatico + backoff. NON blocca mai le richieste HTTP.
- /broker/snapshot legge lo stato condiviso (mai un connect sincrono) -> non crasha.
- Conserva l'ultimo snapshot valido: se IBKR va offline, lo restituisce con
  status="stale" e stale=true (la UI mostra "Ultimo dato disponibile").
- Logging chiaro dei cambi di stato: connected / disconnected / retrying /
  gateway_unavailable / stale.
"""
from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any, Optional

log = logging.getLogger("trady-api.gateway")


def _now_iso() -> str:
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


class GatewayPoller:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._state = "init"
        # stato condiviso
        self.connected = False
        self.last_metrics: Optional[dict[str, Any]] = None
        self.last_account: Optional[str] = None
        self.last_currency: Optional[str] = None
        self.last_positions: list[dict[str, Any]] = []
        self.last_success_mono: Optional[float] = None
        self.last_success_iso: Optional[str] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="ibkr-poller", daemon=True)
        self._thread.start()
        log.info("gateway poller avviato")

    def stop(self) -> None:
        self._stop.set()

    def _set_state(self, state: str, detail: str = "") -> None:
        if state != self._state:
            self._state = state
            log.info("gateway state -> %s %s", state, detail)

    def _run(self) -> None:
        host = os.getenv("IBKR_HOST", "127.0.0.1")
        port = int(os.getenv("IBKR_PORT", "4002"))
        client_id = int(os.getenv("IBKR_CLIENT_ID", "11"))
        account_id = os.getenv("IBKR_ACCOUNT_ID", "DUN049578")
        timeout = float(os.getenv("IBKR_CONNECT_TIMEOUT", "4"))
        poll = float(os.getenv("POLL_INTERVAL", "5"))
        backoff_min, backoff_max = 3.0, 30.0
        backoff = backoff_min

        # eventkit/ib_insync chiamano get_event_loop() all'IMPORT: serve un loop
        # PRIMA dell'import. SelectorEventLoop standard (NON uvloop).
        asyncio.set_event_loop(asyncio.SelectorEventLoop())
        try:
            from ib_insync import IB
        except Exception as exc:  # pragma: no cover
            self._set_state("error", f"import ib_insync fallito: {exc}")
            return

        ib = IB()
        attempt = 0
        while not self._stop.is_set():
            if not ib.isConnected():
                attempt += 1
                log.info("retrying: connessione a %s:%s (tentativo %d, backoff %.0fs)", host, port, attempt, backoff)
                try:
                    ib.connect(host, port, clientId=client_id, timeout=timeout, readonly=True)
                    attempt, backoff = 0, backoff_min
                    with self._lock:
                        self.connected = True
                    self._set_state("connected", f"{host}:{port} account={account_id} (read-only)")
                except (ConnectionRefusedError, OSError, asyncio.TimeoutError, TimeoutError) as exc:
                    with self._lock:
                        self.connected = False
                    self._set_state("gateway_unavailable", f"{type(exc).__name__}")
                    try:
                        ib.disconnect()
                    except Exception:
                        pass
                    self._stop.wait(backoff)
                    backoff = min(backoff_max, backoff * 1.6)
                    continue
                except Exception as exc:
                    with self._lock:
                        self.connected = False
                    self._set_state("error", f"{type(exc).__name__}: {exc}")
                    try:
                        ib.disconnect()
                    except Exception:
                        pass
                    self._stop.wait(backoff)
                    backoff = min(backoff_max, backoff * 1.6)
                    continue

            # connesso: leggi snapshot (sola lettura)
            try:
                account = account_id or (ib.managedAccounts() or [""])[0] or ""
                rows = ib.accountSummary(account)
                tags: dict[str, str] = {}
                currency: Optional[str] = None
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

                with self._lock:
                    self.connected = True
                    self.last_metrics = metrics
                    self.last_account = account or account_id
                    self.last_currency = currency
                    self.last_positions = positions
                    self.last_success_mono = time.monotonic()
                    self.last_success_iso = _now_iso()
                self._set_state("connected", "")
            except Exception as exc:
                # probabile disconnessione durante la lettura
                with self._lock:
                    self.connected = False
                self._set_state("disconnected", f"lettura fallita: {type(exc).__name__} (servo ultimo dato come stale)")
                try:
                    ib.disconnect()
                except Exception:
                    pass

            self._stop.wait(poll)

        try:
            ib.disconnect()
        except Exception:
            pass

    def get_snapshot(self) -> dict[str, Any]:
        """Risposta SEMPRE stabile e immediata (legge solo lo stato condiviso)."""
        account_default = os.getenv("IBKR_ACCOUNT_ID", "DUN049578")
        with self._lock:
            connected = self.connected
            metrics = self.last_metrics
            account = self.last_account or account_default
            currency = self.last_currency
            positions = list(self.last_positions)
            ts_iso = self.last_success_iso
            ts_mono = self.last_success_mono

        age = round(time.monotonic() - ts_mono, 1) if ts_mono is not None else None

        if metrics is None:
            # non abbiamo MAI ricevuto dati
            return {
                "status": "disconnected",
                "stale": False,
                "account_id": account_default,
                "currency": None,
                "metrics": _empty_metrics(),
                "positions": [],
                "updated_at": _now_iso(),
                "last_update_age_seconds": None,
            }

        status = "ready" if connected else "stale"
        return {
            "status": status,
            "stale": not connected,
            "account_id": account,
            "currency": currency,
            "metrics": metrics,
            "positions": positions,
            "updated_at": ts_iso,
            "last_update_age_seconds": age,
        }


poller = GatewayPoller()
