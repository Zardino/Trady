# PaperBot

Sistema **Python** multi-stage per costruire dataset azionari S&P 500, addestrare modelli
di generazione segnali, eseguire backtest e validare progressivamente la robustezza fino a
una decisione **GO / NO-GO** per paper trading realistico.

> Non c'è esecuzione ordini: "paper trading readiness" significa **validazione / gating**, non
> instradamento di ordini reali. La pipeline ML resta il cuore del progetto; in `apps/` vive una
> **dashboard read-only** (Next.js + bridge FastAPI verso IBKR Paper) che mostra solo il saldo del
> conto, senza alcuna logica di trading. Vedi [apps/trady-web](apps/trady-web/README.md) e
> [apps/trady-api](apps/trady-api/README.md).

- **Linguaggio:** Python. **Librerie:** pandas, pyarrow, yfinance, requests, catboost, scikit-learn, scipy, rich, lxml.
- **Esecuzione:** invocazione diretta di script (`python scripts/...`). Nessun packaging/Docker.
- **Codice:** ~14k righe in `scripts/` (123 entry point). Vedi **[scripts/README.md](scripts/README.md)** per l'indice completo.

---

## Struttura del progetto

```
PaperBot/
├── README.md                  ← questo file
├── requirements.txt           ← dipendenze (pip install -r)
├── .env                       ← chiavi opzionali (FRED_API_KEY, SEC_USER_AGENT) — non committato
├── config/                    ← 7 config JSON condivise (dati, training, signal, backtest, readiness)
├── scripts/                   ← TUTTO il codice (123 script) — vedi scripts/README.md
├── docs/                      ← documentazione (audit tecnico datato)
│
├── apps/                      ← dashboard read-only (DISACCOPPIATA dalla pipeline ML)
│   ├── trady-web/             ← Next.js (App Router, TS): src/{app,components,lib,config}
│   └── trady-api/             ← FastAPI read-only verso IBKR Paper (config/schemas/routers)
│
├── AZIONI/                    ← data lake per-ticker (history/info/...) [gitignored]
├── DATI_AGGIUNTIVI/           ← dati macro/SEC/sector/breadth + manifest [gitignored]
├── data_inventory/            ← output audit dati [gitignored]
│
├── FULL_DATASET/              ← dataset ML canonico: raw→processed→targets→features→ml_ready [gitignored]
│
├── FULL_MODEL/                ← signal engine ibrido (regressor+classifier) [gitignored]
├── FULL_MODEL_CLASSIFIER/     ← signal engine classifier puro (baseline) [gitignored]
├── FULL_MODEL_EXPERIMENTS/    ← baseline/ranking variants (ricerca) [gitignored]
│
├── SERIOUS_MODEL/             ← pipeline champion (candidati→champion→backtest→readiness) [gitignored]
├── SERIOUS_RISK_MANAGED/      ← risk overlay gen-1 [gitignored]
├── SERIOUS_RISK_PHASE3/       ← strategie regime-aware / low-turnover [gitignored]
├── SERIOUS_RISK_PHASE4/       ← anti-leakage, walk-forward, cost stress, GO/NO-GO [gitignored]
├── SERIOUS_RISK_PHASE5/ …5_1/ …5_2/  ← point-in-time audit, attribution, reconciliation [gitignored]
└── SERIOUS_RISK_PHASE6/ …6B_FREE_PIT/ ← costruzione universo point-in-time (proxy + fonti free) [gitignored]
```

> ⚠️ I nomi delle directory di output e dei file in `scripts/` sono **accoppiati al codice**
> (referenziati per nome dai runner e dai calcoli di path). Non rinominarli/spostarli senza
> aggiornare i riferimenti. Le cartelle di output sono in `.gitignore` (dati pesanti rigenerabili).

---

## Flusso end-to-end

```
S&P500 universe + raw data (yfinance/FRED/SEC)
   → FULL_DATASET/ (processed → targets → features → ml_ready: train/val/test/forward)
      → SERIOUS_MODEL/ (champion CatBoost + segnali ranked BUY/HOLD/SELL + backtest)
         → SERIOUS_RISK_MANAGED → PHASE3 (regime) → PHASE4 (anti-leakage/robustness)
            → PHASE5 / 5.1 / 5.2 (point-in-time audit, attribution)
               → PHASE6 / 6B (costruzione universo point-in-time) → decisione GO/NO-GO
```

---

## Setup

```bash
pip install -r requirements.txt
```

Chiavi opzionali in `.env` (fonti gratuite):

```bash
FRED_API_KEY=la_tua_chiave_fred
SEC_USER_AGENT=PaperBot/1.0 tua_email@example.com
```

---

## Comandi principali

**1. Costruzione dataset ML** (output → `FULL_DATASET/`):
```bash
python scripts/full_run_all.py
```

**2. Training signal engine** (smoke = veloce, full = lento; valuta `fast` prima di `full`):
```bash
python scripts/model_run_all.py --mode smoke|fast|full          # FULL_MODEL
python scripts/classifier_run_all.py --mode smoke|fast|full     # FULL_MODEL_CLASSIFIER
```

**3. Pipeline champion + backtest + readiness** (output → `SERIOUS_MODEL/`):
```bash
python scripts/serious_run_all.py
```

**4. Risk overlay e validazione** (in ordine):
```bash
python scripts/risk_run_all.py            # → SERIOUS_RISK_MANAGED
python scripts/risk_phase3_run_all.py     # → SERIOUS_RISK_PHASE3
python scripts/risk_phase4_run_all.py     # → SERIOUS_RISK_PHASE4 (GO/NO-GO)
python scripts/risk_phase5_run_all.py     # → SERIOUS_RISK_PHASE5
python scripts/risk_phase6b_run_all.py    # → SERIOUS_RISK_PHASE6B_FREE_PIT
```

**Acquisizione dati aggiuntivi** (legacy, → `DATI_AGGIUNTIVI/`):
```bash
python scripts/09_download_all_missing_data.py --resume --start-date 2000-01-01
python scripts/10_validate_additional_data.py
```

Indice completo degli script: **[scripts/README.md](scripts/README.md)**.

---

## Dashboard read-only (`apps/`)

Due app **indipendenti** dalla pipeline ML (nessun import incrociato):

- **`apps/trady-web`** — Next.js (TS, App Router). UI; struttura sotto `src/`
  (`app/` route, `components/` + `components/dashboard/`, `lib/` data-layer, `config/`).
- **`apps/trady-api`** — FastAPI read-only: espone `/broker/snapshot` (saldo IBKR Paper).

```bash
# backend (porta 8000)
cd apps/trady-api && /root/PaperBot/.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
# frontend (porta 3001; proxa /broker/* -> :8000)
cd apps/trady-web && npm install && npm run dev
# qualità FE: npm run lint · npm run type-check · npm test    ·    qualità API: pytest
```

Dettagli: [apps/trady-web/README.md](apps/trady-web/README.md) · [apps/trady-api/README.md](apps/trady-api/README.md).

---

## Artefatti utili da consultare (output, dopo l'esecuzione)

| File | Cosa contiene |
|------|---------------|
| `FULL_DATASET/ml_ready/{train,validation,test,forward}.parquet` | dataset finale per i modelli |
| `SERIOUS_MODEL/models/champion/champion_metadata.json` | champion selezionato + metriche |
| `SERIOUS_MODEL/signals/latest_signals.csv` | ultimi segnali ranked BUY/HOLD/SELL |
| `SERIOUS_MODEL/reports/backtest_summary.csv` | metriche per strategia |
| `SERIOUS_RISK_PHASE4/audit/go_no_go_decision.json` | decisione GO/NO-GO + metriche realistic-cost |
| `SERIOUS_RISK_PHASE6B_FREE_PIT/reports/phase6b_go_no_go.md` | ultima decisione point-in-time |

---

## Stato attuale (verificato)

- **Champion:** `FULL_MODEL_CLASSIFIER_full` (il classifier baseline batte i candidati fast in SERIOUS_MODEL).
- **Performance backtest (realistic cost):** Sharpe ~1.62, CAGR ~0.42, max drawdown ~-0.20.
- **Blocker aperto — survivorship / point-in-time:** l'universo usa i **costituenti correnti** S&P 500
  (Wikipedia), quindi manca una membership storica **point-in-time** verificata. Le fasi 5/6/6B hanno
  tentato di costruirla (anche da fonti gratuite cross-source) ma l'ultima decisione resta
  **`FREE_PIT_INCONCLUSIVE`** (`ONLY_PROXY_AVAILABLE`). Il GO pieno al paper trading è quindi **bloccato**
  finché non si ottiene un universo point-in-time storico affidabile.

---

## Convenzioni e limiti

- Modelli: CatBoost. Target: `excess_return_5d`, `target_top_20pct_5d`, `target_buy_hold_sell_5d`.
- Split temporali (da `config/`): train 2000–2018, validation 2019–2021, test 2022–2024, forward 2025→oggi.
- Pipeline ML: nessun test pytest formale (verifica via runner + report/status JSON). Le app in
  `apps/` hanno invece lint, type-check e test (vitest per il web, pytest per l'api).
- FRED richiede API key gratuita; earnings gratuiti possono essere incompleti; SEC raw JSON non ancora
  trasformato in feature; i fondamentali vanno allineati causalmente per data di filing.
- Documentazione di approfondimento (snapshot audit datato, parzialmente storico): `docs/project-audit-2026-05-28.txt`.
