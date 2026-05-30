# AGENTS.md — Trady Trading Dashboard

> Ottimizzato per Codex `/goal` mode · Versione 1.0 · Maggio 2026

-----

## MISSIONE PRINCIPALE

Costruire **Trady**, una dashboard di trading professionale per uso personale, collegata a **Interactive Brokers (IBKR)** tramite IBKR Gateway, con supporto **Paper Trading** attivo e architettura predisposta per Live Trading futuro. La dashboard è accessibile via browser su VPS Linux e via **Tailscale** anche da iPhone (responsive/PWA).

-----

## DEFINIZIONE DI DONE (CRITERI DI ACCETTAZIONE)

Il progetto è completato quando:

- [ ] La sidebar con tutte le sezioni è navigabile e funzionante
- [ ] I KPI in cima alla Dashboard si aggiornano in real-time via WebSocket
- [ ] Il grafico performance portafoglio multi-linea è funzionante con tutti i timeframe
- [ ] Le posizioni aperte mostrano P&L live in stile eToro
- [ ] La ricerca ticker nella topbar apre un modal stile eToro per piazzare ordini manuali
- [ ] La sezione Markets mostra news live per i ticker in portafoglio
- [ ] Il System Status mostra semaforo 3 stati per ogni componente
- [ ] Le notifiche push iOS funzionano via Ntfy
- [ ] L’export CSV e PDF funziona dalla sezione Impostazioni
- [ ] La connessione IBKR Gateway è stabile e riconnette automaticamente
- [ ] L’app è accessibile e responsive su iPhone via Tailscale

-----

## STACK TECNOLOGICO

### Frontend

- **Framework**: Next.js 14+ con TypeScript (App Router)
- **Styling**: Tailwind CSS — solo dark mode (`#0f1117` background, `#1a1d27` cards)
- **Grafici**: TradingView Lightweight Charts (performance, candlestick) + Recharts (donut allocation)
- **State Management**: Zustand
- **WebSocket client**: native browser WebSocket API
- **Notifiche**: Ntfy.sh (push iOS)
- **PWA**: next-pwa per accesso da iPhone via Tailscale

### Backend

- **Runtime**: Python 3.11+
- **Framework**: FastAPI
- **WebSocket server**: FastAPI WebSocket + asyncio
- **Task queue**: Celery + Redis (per job ricorrenti: news fetch, alert check)
- **Database**: PostgreSQL (produzione) con SQLAlchemy ORM + Alembic migrations
- **Cache**: Redis

### Integrazione IBKR

- **Metodo**: IBKR Gateway (porta locale `4001` paper, `4003` live)
- **Libreria**: `ib_insync` (async, stabile, mantenuta)
- **Connessione**: WebSocket bridge — il backend si connette a IBKR Gateway e ri-espone i dati via WebSocket al frontend

### News

- **Provider**: Finnhub API (free tier) — news per ticker
- **Fallback**: Yahoo Finance RSS feed

### Notifiche Push

- **Sistema**: Ntfy.sh self-hosted sul VPS
- **App iPhone**: Ntfy (gratuita su App Store)
- **Trigger**: alert personalizzabili configurati dalla sezione Notifiche

### Deploy

- **VPS**: Linux Ubuntu 22.04+
- **Reverse proxy**: Nginx
- **Process manager**: PM2 (frontend) + Supervisor (backend Python)
- **Accesso remoto**: Tailscale (nessuna porta esposta pubblicamente)

-----

## STRUTTURA CARTELLE

```
trady/
├── AGENTS.md                  ← questo file
├── frontend/                  ← Next.js app
│   ├── app/
│   │   ├── layout.tsx
│   │   ├── page.tsx           ← redirect a /dashboard
│   │   ├── dashboard/
│   │   ├── markets/
│   │   ├── portfolio/
│   │   ├── orders/
│   │   ├── signals/
│   │   ├── risk/
│   │   └── settings/
│   ├── components/
│   │   ├── layout/
│   │   │   ├── Sidebar.tsx
│   │   │   ├── Topbar.tsx
│   │   │   └── SearchModal.tsx
│   │   ├── dashboard/
│   │   │   ├── KPICards.tsx
│   │   │   ├── PortfolioChart.tsx
│   │   │   ├── RecentTrades.tsx
│   │   │   ├── PortfolioAllocation.tsx
│   │   │   ├── TopTrade.tsx
│   │   │   └── SystemStatus.tsx
│   │   ├── orders/
│   │   │   ├── OrderModal.tsx
│   │   │   ├── OrderConfirmPopup.tsx
│   │   │   └── OpenPositions.tsx
│   │   ├── portfolio/
│   │   │   ├── PortfolioList.tsx
│   │   │   ├── PortfolioDetail.tsx
│   │   │   └── TradeHistory.tsx
│   │   ├── markets/
│   │   │   └── NewsHub.tsx
│   │   ├── risk/
│   │   │   └── RiskMetrics.tsx
│   │   ├── signals/
│   │   │   └── SignalsPlaceholder.tsx
│   │   └── settings/
│   │       ├── ModelInfo.tsx
│   │       ├── NotificationSettings.tsx
│   │       ├── ExportTools.tsx
│   │       └── IBKRConnection.tsx
│   ├── lib/
│   │   ├── websocket.ts
│   │   ├── api.ts
│   │   └── store.ts           ← Zustand stores
│   └── public/
│       └── manifest.json      ← PWA manifest
├── backend/
│   ├── main.py                ← FastAPI entrypoint
│   ├── routers/
│   │   ├── portfolio.py
│   │   ├── orders.py
│   │   ├── trades.py
│   │   ├── markets.py
│   │   ├── risk.py
│   │   ├── system.py
│   │   └── settings.py
│   ├── services/
│   │   ├── ibkr_service.py    ← ib_insync wrapper
│   │   ├── news_service.py    ← Finnhub + RSS
│   │   ├── notification_service.py  ← Ntfy
│   │   ├── risk_service.py
│   │   └── export_service.py
│   ├── websocket/
│   │   ├── manager.py         ← WebSocket connection manager
│   │   └── handlers.py        ← eventi real-time
│   ├── models/
│   │   ├── portfolio.py
│   │   ├── trade.py
│   │   ├── order.py
│   │   └── alert.py
│   ├── db/
│   │   ├── database.py
│   │   └── migrations/        ← Alembic
│   ├── celery_app.py
│   └── tasks/
│       ├── news_fetch.py
│       └── alert_check.py
├── nginx/
│   └── trady.conf
├── docker-compose.yml         ← PostgreSQL + Redis locali
└── .env.example
```

-----

## SEZIONI DELL’APP — SPECIFICHE DETTAGLIATE

### 1. LAYOUT GLOBALE

**Sidebar sinistra** (collassabile, larghezza ~220px espansa / ~60px compressa):

- Logo “Trady” con icona in cima
- Voci di menu con icona + label:
  - Dashboard (attivo di default)
  - Markets
  - Portfolio
  - Orders
  - Signals ← badge numerico rosso con count segnali attivi
  - Risk
  - Settings
- In fondo: versione app (`v1.0.x`) + Account ID IBKR
- Toggle dark mode (solo dark, il toggle è placeholder)

**Topbar** (header superiore):

- Barra di ricerca ticker (`Cerca azioni, assets...`) con shortcut `⌘K`
  - Al click/shortcut apre `SearchModal` in stile eToro
  - Risultati real-time mentre si digita
  - Cliccando un ticker si apre `OrderModal`
- Data e ora in tempo reale (aggiornamento ogni secondo)
- Icona campanello (notifiche)
- Icona chat
- Badge account IBKR con tipo (Paper/Live) e Account ID

-----

### 2. DASHBOARD (pagina principale)

#### KPI Cards (riga superiore, 4 card):

|Card           |Valore            |Sottotitolo                        |
|---------------|------------------|-----------------------------------|
|Total Balance  |`€ totale virtual`|N portafogli · global virtual total|
|Daily P&L      |`€ giornaliero`   |% Internal P&L                     |
|Realized Return|`€`               |% unrealized                       |
|Open Positions |numero            |N positions · N orders             |

- Ogni card ha icona azione (email/grafico/freccia/borsa)
- Valori positivi = verde `#00c896`, negativi = rosso `#ff4757`
- Aggiornamento real-time via WebSocket

#### Sezione Portafogli (area centrale sinistra):

- Header con tabs: `★ 1D 1W 1M 3M YTD All` + dropdown “Portfolio selector”
- Switch vista: `Portfolio performance - real history`
- **Grafico principale**: TradingView Lightweight Charts
  - Equity curve multi-portafoglio
  - Ogni portafoglio ha colore linea diverso (palette predefinita)
  - Possibilità di selezionare/deselezionare portafogli (checkbox colorate)
  - Hover mostra tooltip con valori per ogni portafoglio
  - Area chart con gradiente sotto la linea principale
- Sotto il grafico: `Capital flow` e `TV` (TradingView link)
- Stato: se dati non disponibili → messaggio placeholder elegante

#### Recent Trades (tabella inferiore):

- Colonne: Symbol | Durata | P&L% | Status
- Ogni riga è **cliccabile** → apre pannello slide-over `TradeHistory`
  - Lista trade effettuati in ordine cronologico
  - Ogni trade è cliccabile → `TradeDetail` modal con:
    - Symbol, Side (BUY/SELL)
    - Orario apertura e chiusura
    - Entry price, Exit price
    - Quantità, Commissioni
    - P&L assoluto e percentuale
    - Durata del trade
    - Portfolio di appartenenza
- Link “View All Trades →”

#### Top Trade (colonna destra, card piccola):

- Tabella: Rank | Symbol | P&L | %
- Se vuoto: “No broker executions available; using Virtual Portfolio Engine trades if available”

#### Portfolio Allocation (colonna destra):

- **Donut chart** (Recharts) con colori per asset
- Totale al centro in euro
- Legenda: ticker + % peso
- Link “View Details →”

#### System Status (colonna destra, in fondo):

- Griglia 2x2 con componenti:
  - **VPS**: CPU %, RAM %, uptime
  - **Broker**: stato connessione IBKR Gateway, tipo account
  - **Data Feed**: stato feed dati real-time
  - **Bot**: stato del processo bot esterno (polling file di stato)
- Ogni componente: punto colorato animato
  - 🟢 Verde pulsante = Online
  - 🟡 Giallo = Warning (latenza alta, reconnecting)
  - 🔴 Rosso = Error (offline, disconnesso)
- Link “View System Logs →” → apre pannello log in-app (scrollabile, 500 righe max, auto-scroll)

-----

### 3. MARKETS (News Hub)

- Legge i ticker presenti in tutti i portafogli attivi
- Per ogni ticker: card news con:
  - Titolo articolo
  - Fonte + timestamp
  - Sentiment badge (Bullish/Bearish/Neutral) — calcolato da Finnhub
  - Link “Leggi articolo →” (apre in nuova tab)
- Filtro per ticker in cima
- Refresh automatico ogni 5 minuti
- Fonte: **Finnhub** `/news?category=company&symbol=TICKER` (free tier)
- Fallback: Yahoo Finance RSS

-----

### 4. PORTFOLIO

- Lista portafogli con card per ognuno:
  - Nome portafoglio
  - Capitale allocato (default 100.000 €)
  - P&L totale assoluto e %
  - N posizioni aperte
  - Mini sparkline performance ultimi 30gg
- **Pulsante “+ Nuovo Portafoglio”** → modal creazione (nome, note)
- Click su portafoglio → `PortfolioDetail`:
  - Grafico equity curve stile eToro (TradingView Lightweight Charts)
  - Timeframe: 1D, 1W, 1M, 3M, YTD, All
  - Posizioni aperte: card stile eToro
    - Ticker, Side, Entry price, P&L live, %
    - Click → espande dettaglio con SL/TP, quantità, data apertura
  - Storico trade (tabella cronologica)
  - Metriche: Win Rate, Avg Trade Duration, Best Trade, Worst Trade

-----

### 5. ORDERS

- Posizioni aperte in stile eToro:
  - Card per ogni posizione con:
    - Ticker + logo (Clearbit logo API)
    - Side (BUY/SELL) con colore
    - Entry price, prezzo corrente, variazione %
    - P&L live in € e %
    - Quantità, leverage (se applicabile)
    - Bottoni: “Chiudi posizione” (popup conferma) | “Modifica”
- Tabs: `Aperte` | `In attesa` | `Storico`
- Tipi ordine supportati: Market, Limit, Stop, Stop-Limit, Trailing Stop
- Ogni ordine in attesa: mostra tipo, prezzo target, scadenza (GTC/GTD/DAY)

-----

### 6. SIGNALS

- **Placeholder** elegante con messaggio: “Modulo segnali in arrivo”
- Struttura predisposta per ricevere segnali dal bot via API endpoint `/api/signals`
- Endpoint già implementato nel backend: `POST /api/signals` (bot → dashboard)
- Formato segnale atteso:

```json
{
  "symbol": "NVDA",
  "action": "BUY",
  "confidence": 0.87,
  "entry": 132.50,
  "stop_loss": 128.00,
  "take_profit": 140.00,
  "strategy": "momentum_v2",
  "timestamp": "2026-05-29T10:30:00Z"
}
```

- Badge count in sidebar conta segnali non letti

-----

### 7. RISK

Metriche mostrate (aggiornamento ogni 30 secondi):

|Metrica           |Descrizione                      |
|------------------|---------------------------------|
|Max Drawdown      |% massima perdita dal picco      |
|Current Drawdown  |% drawdown attuale               |
|Exposure %        |% del capitale investito         |
|Leverage medio    |leverage medio portafoglio       |
|VAR (95%)         |Value at Risk a 1 giorno         |
|Sharpe Ratio      |rendimento aggiustato per rischio|
|Win Rate          |% trade in profitto              |
|Profit Factor     |gross profit / gross loss        |
|Avg Win / Avg Loss|rapporto medio vincita/perdita   |

- Ogni metrica ha barra progress visiva e soglia di allerta configurabile
- Alert visivi: verde/giallo/rosso in base alle soglie
- Grafici: distribuzione P&L per trade (istogramma), drawdown nel tempo

-----

### 8. SETTINGS

Sezioni interne:

#### Connessione IBKR

- Host: `127.0.0.1`, Porta: `4001` (paper) / `4003` (live)
- Client ID configurabile
- Bottone “Test connessione” con feedback live
- Switch Paper/Live (bloccato su Paper, con label “Coming soon”)
- Stato connessione in tempo reale

#### Modello AI (Info Bot)

- Nome modello in uso
- Data ultimo training
- N. azioni su cui è stato addestrato
- N. epoche / durata training
- Versione strategia attiva
- Solo lettura (nessuna modifica da UI)

#### Notifiche

- Configurazione Ntfy: URL server, topic
- Alert personalizzabili:
  - Drawdown supera X%
  - Posizione in perdita di X%
  - P&L giornaliero supera ±X€
  - Nuovo segnale del bot
  - Sistema offline
- Toggle on/off per ogni alert
- Test notifica push

#### Export Dati

- Export CSV: storico trade (range date selezionabile)
- Export PDF: report mensile (mese selezionabile)
- Bottoni con progress indicator durante generazione

#### Gestione Portafogli

- (Rimanda alla sezione Portfolio per la gestione principale)

-----

### 9. SEARCH MODAL (stile eToro)

Attivabile da topbar con `⌘K` o click sulla barra:

1. **Input search** con autocompletamento
1. Risultati mostrano: ticker, nome azienda, mercato, prezzo attuale, variazione %
1. Click su risultato → `OrderModal`

**OrderModal**:

- Intestazione: ticker + nome + prezzo live
- Mini grafico intraday (TradingView widget)
- Form ordine:
  - Tipo: Market | Limit | Stop | Stop-Limit | Trailing Stop
  - Side: BUY / SELL (toggle visivo)
  - Quantità (shares)
  - Prezzo (se non Market)
  - Selezione portafoglio di destinazione (dropdown)
  - Stop Loss (opzionale)
  - Take Profit (opzionale)
- Bottone “Invia Ordine” → **popup conferma** con riepilogo
- Conferma → invia ordine a IBKR via backend

-----

## LOGICHE BACKEND — IBKR INTEGRATION

### Connessione

```python
# services/ibkr_service.py
from ib_insync import IB, Stock, MarketOrder, LimitOrder

ib = IB()

async def connect():
    await ib.connectAsync('127.0.0.1', 4001, clientId=1)
    # auto-reconnect con retry exponential backoff
```

### Dati Real-Time (WebSocket bridge)

- Backend si iscrive a market data IBKR per i ticker in portafoglio
- Ogni tick prezzo → broadcast a tutti i client WebSocket connessi
- Formato messaggio WebSocket:

```json
{
  "type": "price_update",
  "symbol": "NVDA",
  "price": 133.45,
  "change": 1.23,
  "change_pct": 0.93,
  "timestamp": 1748000000
}
```

- Altri tipi: `portfolio_update`, `order_update`, `system_status`, `signal`

### Ordini

- Validazione lato backend prima di inviare a IBKR
- Log di ogni ordine nel DB
- Status tracking: PENDING → FILLED / CANCELLED / ERROR

-----

## WEBSOCKET — EVENTI FRONTEND

Il client frontend gestisce questi tipi di messaggio:

|Tipo               |Azione UI                               |
|-------------------|----------------------------------------|
|`price_update`     |Aggiorna KPI cards + posizioni aperte   |
|`portfolio_update` |Aggiorna grafico + allocation donut     |
|`order_filled`     |Toast notifica + aggiorna tabella orders|
|`signal`           |Incrementa badge Signals + push Ntfy    |
|`system_status`    |Aggiorna semafori System Status         |
|`connection_status`|Banner connessione in cima              |

-----

## DATABASE — SCHEMA PRINCIPALE

```sql
-- Portafogli virtuali
portfolios (id, name, capital, created_at, is_active)

-- Trade eseguiti
trades (id, portfolio_id, symbol, side, quantity, entry_price, 
        exit_price, entry_time, exit_time, pnl, pnl_pct, 
        commission, strategy, notes)

-- Ordini
orders (id, portfolio_id, symbol, side, order_type, quantity, 
        price, status, ibkr_order_id, created_at, filled_at)

-- Segnali bot
signals (id, symbol, action, confidence, entry, stop_loss, 
         take_profit, strategy, is_read, created_at)

-- Alert configurati
alerts (id, type, threshold, is_active, ntfy_topic, created_at)

-- Log di sistema
system_logs (id, component, level, message, created_at)

-- Performance snapshot (per grafici storici)
portfolio_snapshots (id, portfolio_id, equity, date)
```

-----

## NOTIFICHE PUSH — NTFY

```python
# services/notification_service.py
import httpx

NTFY_URL = "http://localhost:80"  # ntfy self-hosted

async def send_notification(topic: str, title: str, message: str, priority: str = "default"):
    async with httpx.AsyncClient() as client:
        await client.post(
            f"{NTFY_URL}/{topic}",
            headers={
                "Title": title,
                "Priority": priority,
                "Tags": "chart_with_upwards_trend"
            },
            content=message
        )
```

**Setup VPS**:

```bash
# Installa ntfy
sudo apt install ntfy
# oppure Docker
docker run -p 80:80 binwiederhier/ntfy serve
```

**Config iPhone**: installa app Ntfy → subscribe al topic `trady-alerts`

-----

## DESIGN SYSTEM

### Colori

```css
--bg-primary: #0f1117;
--bg-secondary: #1a1d27;
--bg-card: #1e2130;
--bg-hover: #252840;
--accent-blue: #4f8ef7;
--accent-green: #00c896;
--accent-red: #ff4757;
--accent-orange: #ffa502;
--accent-yellow: #ffd32a;
--text-primary: #e8eaf0;
--text-secondary: #8892a4;
--text-muted: #4a5568;
--border: #2d3148;
--sidebar-width: 220px;
--sidebar-collapsed: 60px;
```

### Tipografia

- Font principale: **JetBrains Mono** (numeri finanziari) + **Inter** (testo UI)
- Numeri P&L: sempre monospace, verde/rosso
- KPI values: 24-32px, bold

### Componenti ricorrenti

- **Card**: `bg-card`, border `1px solid border`, border-radius `12px`, padding `16px`
- **Badge status**: punto colorato 8px + label
- **Skeleton loader**: durante caricamento dati
- **Toast**: angolo in basso a destra, auto-dismiss 4s

-----

## DEPLOYMENT VPS

```nginx
# nginx/trady.conf
server {
    listen 80;
    server_name trady.local;  # accessibile via Tailscale

    location /api {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }

    location /ws {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "Upgrade";
    }

    location / {
        proxy_pass http://127.0.0.1:3000;
    }
}
```

**Avvio servizi**:

```bash
# Frontend
cd frontend && npm run build && pm2 start npm --name "trady-frontend" -- start

# Backend
cd backend && pm2 start "uvicorn main:app --host 0.0.0.0 --port 8000" --name "trady-backend"

# Redis
sudo systemctl start redis

# PostgreSQL
sudo systemctl start postgresql

# IBKR Gateway (già in esecuzione separatamente)
```

-----

## VINCOLI E REGOLE PER CODEX

1. **Non modificare** la struttura cartelle senza aggiornare questo file
1. **Sempre** gestire il caso di connessione IBKR assente (modalità offline con dati mock)
1. **Mai** esporre credenziali o chiavi API nel codice — usare sempre `.env`
1. **Tutti** i valori monetari in EUR con 2 decimali
1. **Tutti** i timestamp salvati in UTC, mostrati in ora locale utente
1. **Ogni** chiamata WebSocket deve gestire reconnect automatico con backoff
1. **Ogni** operazione di ordine deve passare per popup di conferma
1. **TypeScript strict mode** attivo su tutto il frontend
1. **Sempre** usare `ib_insync` async — mai le versioni sync bloccanti
1. Il switch Paper/Live nelle impostazioni è **visibile ma disabilitato** (label “Coming soon — configurabile nel codice”)

-----

## COMANDI DI VALIDAZIONE

Codex deve eseguire questi check prima di considerare completato ogni step:

```bash
# Frontend
cd frontend
npm run type-check    # zero TypeScript errors
npm run lint          # zero ESLint errors
npm run build         # build production senza errori

# Backend
cd backend
python -m pytest tests/ -v          # tutti i test passano
python -m mypy . --ignore-missing-imports  # zero type errors
ruff check .                         # zero linting errors

# Integrazione
curl http://localhost:8000/health    # {"status": "ok"}
curl http://localhost:8000/api/portfolio  # risponde con JSON valido
```

-----

## GOAL CONSIGLIATO PER CODEX /goal

Copia questo testo nel terminale dopo `/goal`:

```
Leggi AGENTS.md integralmente. 
Costruisci il progetto Trady seguendo esattamente le specifiche.
Inizia dalla struttura base: setup Next.js frontend + FastAPI backend + PostgreSQL + Redis.
Poi implementa la Dashboard principale con KPI cards, grafico portafoglio multi-linea, 
Recent Trades cliccabili, Portfolio Allocation donut e System Status semaforo.
Poi aggiungi la connessione IBKR via ib_insync con WebSocket bridge real-time.
Poi implementa le sezioni Orders, Portfolio, Markets (news hub), Risk e Settings.
Poi configura Ntfy per notifiche push e il sistema di alert.
Infine configura Nginx e PM2 per il deploy su VPS Linux.
Valida ogni step con i comandi in AGENTS.md sezione "Comandi di Validazione".
Non passare allo step successivo finché il precedente non è validato.
```

-----

*Generato il 29 Maggio 2026 — Trady v1.0*