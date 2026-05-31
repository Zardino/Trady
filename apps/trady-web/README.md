# Trady Web — dashboard (Next.js)

UI **read-only** della dashboard Trady. Solo grafica + due card collegate a dati reali
IBKR Paper (saldo e posizioni). Nessuna logica di trading.

## Stack
Next.js 15 (App Router, TypeScript), Tailwind (reset base) + CSS scritto a mano in
`src/app/globals.css`, icone `lucide-react`. Stato dati via React Context (`useBrokerSnapshot`).

## Struttura (`src/`)
```
src/
  app/                       route: page.tsx (home, composizione), trades/, system-logs/,
                             layout.tsx, globals.css (tutto lo stile, ~2900 righe)
  components/
    dashboard/               sezioni della home (sidebar, topbar, kpi-grid,
                             portfolio-performance-card, recent-trades, portfolio-card, right-rail)
    total-balance-card.tsx   KPI con dati reali IBKR (occhiolino + count-up)
    open-positions-card.tsx  KPI con dati reali IBKR (totale + split long/short)
  lib/
    types.ts                 tipi di dominio (BrokerSnapshot, Position, TradeRecord, ...)
    format.ts                formatter unici (currency/age/percent)
    positions.ts             summarizePositions() — logica pura long/short (testata)
    api/                     client.ts (apiFetch), snapshot.ts, resources.ts (real→mock fallback), mock.ts
    hooks/use-broker-snapshot.tsx   Provider + hook: UNA fetch /broker/snapshot condivisa (poll 10s)
  config/dashboard.ts        contenuti placeholder + tipi NavItem/Kpi
```

Regole architetturali:
- **Nessun componente fa `fetch('/broker/snapshot')` diretto**: tutto passa da `useBrokerSnapshot`
  (espone `data`, `isLoading`, `error`, `lastUpdatedAt`, `isFallback`, `refetch`).
- Alias import `@/*` → `./src/*`.
- Le chiamate `/dashboard/*` usano `fetchResource` (prova il backend reale, fallback al mock
  finché gli endpoint non esistono lato API).

## Comandi
```bash
npm install
npm run dev          # dev server :3001 (proxa /broker,/dashboard,... -> backend :8000)
npm run build        # build di produzione
npm run lint         # eslint (next/core-web-vitals)
npm run type-check   # tsc --noEmit
npm test             # vitest (format + logica pura)
```

Il dev server proxa le API al backend via i rewrite in [next.config.ts](./next.config.ts)
(`TRADY_BACKEND_URL`, default `http://127.0.0.1:8000`). Vedi [apps/trady-api](../trady-api/README.md).
