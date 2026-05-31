# Trady API — bridge IBKR read-only

Backend **FastAPI in sola lettura** che espone il saldo del conto **IBKR Paper**
alla dashboard Trady. Nessun trading: niente ordini, BUY/SELL, strategie o live.

## Endpoint

| Metodo | Path | Descrizione |
|--------|------|-------------|
| GET | `/health` | stato del servizio |
| GET | `/broker/snapshot` | saldo/metriche IBKR paper (shape stabile anche se disconnesso) |

Shape di `/broker/snapshot`:
```json
{
  "status": "ready" | "disconnected" | "error",
  "account_id": "DUN049578",
  "currency": "USD" | "EUR" | null,
  "metrics": {
    "net_liquidation": number|null, "total_cash": number|null,
    "buying_power": number|null, "unrealized_pnl": number|null,
    "realized_pnl": number|null, "gross_position_value": number|null,
    "exposure_pct": number|null, "leverage": number|null
  },
  "positions": [],
  "updated_at": "ISO timestamp"
}
```

## Struttura

```
main.py            entrypoint sottile (uvicorn main:app): crea l'app + include i router
config.py          Settings da env (IBKR host/porta/clientId/account/timeouts/poll) — fonte unica
schemas.py         modelli Pydantic (BrokerSnapshot/BrokerMetrics/Position/HealthResponse)
ibkr_client.py     GatewayPoller: thread resiliente verso IB Gateway, snapshot thread-safe
routers/health.py  GET /health
routers/broker.py  GET /broker/snapshot
tests/             pytest (forma snapshot quando IBKR è assente)
```

Test: `/root/PaperBot/.venv/bin/python -m pytest tests/` (deps dev: `requirements-dev.txt`).

## Architettura locale (niente porte pubbliche)

```
Browser (tailnet) → Next dev :3001 → [rewrite /broker/*] → 127.0.0.1:8000 (questo backend)
                                                            → 127.0.0.1:4002 (IB Gateway paper, API)
```
Il backend ascolta solo su `127.0.0.1:8000`; l'API IBKR è solo locale (`127.0.0.1:4002`).

## Avvio

```bash
cd apps/trady-api
cp .env.example .env            # nessun segreto: solo host/porta/account
/root/PaperBot/.venv/bin/pip install -r requirements.txt
/root/PaperBot/.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
```

Oppure come servizio: vedi [deploy/trady-api.service](./deploy/trady-api.service).

## IB Gateway (paper) — login manuale via noVNC

Il backend mostra `status: "disconnected"` finché il gateway non è avviato e loggato.
Avvio headless: `ibgateway-ibc-gui-run` (Xvfb + IBC + noVNC su `:6080`).
Il **login lo fa l'utente** nell'UI via noVNC: nessuna credenziale è memorizzata qui.
Unit systemd del gateway: [deploy/ibgateway-paper.service](./deploy/ibgateway-paper.service)
(**preparata, da abilitare solo su conferma**). Config IBC d'esempio:
[deploy/ibc-config.example.ini](./deploy/ibc-config.example.ini).

## Vincoli

- Solo **IBKR Paper** (porta 4002), connessione `readonly=True`.
- Nessuna credenziale in codice o nel repo; `.env` reale gitignorato.
