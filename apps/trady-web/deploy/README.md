# Trady Dashboard — deploy

Web app Next.js (`apps/trady-web`) servita in modo persistente sulla VM ed
esposta in modo privato sul tailnet Tailscale.

## Componenti

- **App**: Next.js 15 (dev server) sulla porta **3001**, bind `0.0.0.0`.
- **Servizio**: [`paperbot-dashboard.service`](./paperbot-dashboard.service)
  (systemd, abilitato al boot, `Restart=always`).
- **Accesso**: `tailscale serve` proxya la porta 3001 su un URL del tailnet.

## Setup da zero

```bash
# 1. dipendenze
cd apps/trady-web
npm install

# 2. servizio systemd (persistenza + auto-restart)
sudo cp deploy/paperbot-dashboard.service /etc/systemd/system/paperbot-dashboard.service
sudo systemctl daemon-reload
sudo systemctl enable --now paperbot-dashboard.service
systemctl status paperbot-dashboard.service

# 3. esposizione sul tailnet (HTTP, privato al tailnet)
tailscale serve --bg --http=80 3001
```

## URL di accesso (tailnet only)

- `http://vmi3300392.tail05268b.ts.net/`  (via tailscale serve)
- `http://100.108.181.75:3001/`            (IP Tailscale diretto)

## Operazioni comuni

```bash
# applicare una modifica al codice (l'hot-reload/inotify NON funziona qui):
sudo systemctl restart paperbot-dashboard.service   # ricompila al primo accesso

# log:
journalctl -u paperbot-dashboard.service -n 100 --no-pager
```

## Note

- È un **dev server** (`next dev`), scelto per l'iterazione UI in corso. Per la
  produzione vera: `next build && next start` (più veloce/leggero), aggiornando
  l'`ExecStart` del service.
- **HTTPS**: per `https://...ts.net` servono i certificati HTTPS abilitati nella
  console Tailscale (admin → DNS → Enable HTTPS), poi `tailscale serve --bg 3001`.
- L'UI è al momento **statica** (placeholder, nessun dato reale). L'implementazione
  originale data-driven (fetch al backend FastAPI) è in
  [`../reference/full-dashboard-original.tsx.bak`](../reference/full-dashboard-original.tsx.bak).
