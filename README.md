# PaperBot Data Pipeline

Pipeline di raccolta dati gratuita/best-effort per preparare dataset di trading dal `2000-01-01` in poi. La pipeline non addestra modelli, non fa backtest, non crea strategie e non interagisce con broker.

## Dati Scaricati

- Market context: `SPY`, `QQQ`, `IWM`, `DIA`, principali indici, volatilita', bond ETF e commodities via yfinance con fallback Stooq.
- Sector ETFs: SPDR settoriali `XLK`, `XLF`, `XLV`, `XLY`, `XLI`, `XLE`, `XLP`, `XLU`, `XLB`, `XLRE`, `XLC`.
- Macro FRED: tassi, inflation, labor market, production, consumer sentiment e stress creditizio. Richiede `FRED_API_KEY` gratuita.
- Treasury curve: dataset combinato creato dai file FRED gia' scaricati.
- Earnings dates: best effort via yfinance.
- SEC EDGAR: raw `submissions` e `companyfacts` JSON, usando CIK ricavato dai file `AZIONI/<ticker>/info.parquet`.
- Market breadth: calcolato localmente dai file `AZIONI/<ticker>/history.parquet`.

## Struttura Output

Tutti i dati aggiuntivi finiscono sotto `DATI_AGGIUNTIVI/`. Il manifest centrale e' scritto in:

- `DATI_AGGIUNTIVI/manifests/download_manifest.csv`
- `DATI_AGGIUNTIVI/manifests/download_manifest.parquet`

Il manifest abilita resume, skip dei file esistenti, tracciamento errori, tentativi e copertura date.

## API Key Opzionali

Crea un file `.env` locale se vuoi usare fonti che richiedono chiavi gratuite:

```bash
FRED_API_KEY=la_tua_chiave_fred
SEC_USER_AGENT=PaperBot/1.0 tua_email@example.com
```

`SEC_USER_AGENT` non e' una API key, ma SEC richiede un User-Agent descrittivo. Se non lo imposti, la pipeline usa un placeholder e stampa un warning.

## Comandi

Installazione:

```bash
pip install -r requirements.txt
```

Audit:

```bash
python scripts/00_audit_existing_data.py
```

Dry run:

```bash
python scripts/09_download_all_missing_data.py --dry-run --start-date 2000-01-01
```

Download completo con dashboard terminale:

```bash
python scripts/09_download_all_missing_data.py --resume --start-date 2000-01-01
```

Solo benchmark:

```bash
python scripts/09_download_all_missing_data.py --only market --resume --start-date 2000-01-01
```

Solo macro:

```bash
python scripts/09_download_all_missing_data.py --only macro --resume --start-date 2000-01-01
```

Solo SEC:

```bash
python scripts/09_download_all_missing_data.py --only sec --resume --start-date 2000-01-01
```

Validazione:

```bash
python scripts/10_validate_additional_data.py
```

Dashboard terminale standalone:

```bash
python scripts/08_download_dashboard.py
```

Dashboard Streamlit opzionale:

```bash
streamlit run scripts/08_streamlit_download_dashboard.py
```

Se Streamlit non e' installato, la pipeline continua a funzionare con la dashboard terminale Rich.

## Anti Rate Limit

La pipeline usa:

- sleep con jitter;
- retry con backoff esponenziale;
- cooldown su errori tipo 429;
- manifest per resume;
- scaricamento sequenziale di default;
- `--max-workers` basso di default.

Per SEC la velocita' e' mantenuta conservativa. Per Nasdaq non viene fatto scraping aggressivo: gli earnings sono best effort via yfinance; se non disponibili, il fallimento viene loggato senza bloccare il resto.

## Training Dashboard

La dashboard Streamlit permette di monitorare e avviare il training del Signal Engine senza modificare dati né fare backtest.

### Avvio rapido (locale)

```bash
# Attiva il virtualenv (se non già attivo)
source .venv/bin/activate

# Avvia la dashboard
streamlit run scripts/model_training_dashboard.py
```

La dashboard si aprirà su http://localhost:8501.

### Avvio su VPS (accesso remoto via Tailscale o SSH tunnel)

```bash
streamlit run scripts/model_training_dashboard.py --server.address 0.0.0.0 --server.port 8501
```

Poi accedi dal browser del tuo PC a `http://<IP_VPS>:8501` (assicurati che la porta 8501 sia raggiungibile, ad es. via Tailscale).

### Come usare la dashboard

1. **Avvia test smoke** — Esegui `python scripts/model_run_all.py --mode smoke` (training leggero per verificare che la pipeline funzioni). Usa questo bottone come primo test ogni volta.
2. **Avvia training selezionato** — Sceglie la modalità con il selectbox (`smoke` / `fast` / `full`) e avvia il training corrispondente.
3. **Ferma processo** — Invia SIGTERM al processo corrente (poi SIGKILL se non si ferma).

### Log

I log si trovano in `FULL_MODEL/logs/`:
- `dashboard_run_<mode>.log` — stdout/stderr del processo avviato
- `train_<mode>.log`, `eval_<mode>.log`, `forward_<mode>.log`, `health_<mode>.log` — log per singola fase

### Perché non avviare `full` prima di `fast`

La modalità `full` può richiedere ore e molte risorse. Prima di avviarla:
1. Verifica che `smoke` completı senza errori.
2. Verifica che `fast` produca metriche accettabili (RMSE, Spearman, AUC).
3. Solo allora avvia `full`.

La dashboard mostra un warning rosso se si seleziona `full`.

### Stato persistente

Il file `FULL_MODEL/dashboard_state.json` conserva l'ultima modalità selezionata, PID, stato e timestamp dell'ultimo run.

---

## Limiti Noti

- FRED richiede una API key gratuita.
- Earnings dates gratuite possono essere incomplete o limitate.
- SEC raw JSON non viene trasformato in feature in questa fase.
- I fondamentali vanno allineati in modo causale in una fase successiva, usando date di pubblicazione/filing.
- Il dataset corrente puo' avere survivorship bias se i ticker in `AZIONI/` sono solo costituenti attuali.
- Questa pipeline prepara i dati; training e backtest sono volutamente esclusi.

## Dashboard Training UI

La dashboard del modello controlla il signal engine in `FULL_MODEL/`. Non fa backtest, non crea strategie, non si collega a broker e non legge o mostra segreti `.env`.

Avvio:

```bash
streamlit run scripts/model_training_dashboard.py
```

Dalla sidebar puoi scegliere:

- `smoke`: verifica veloce end-to-end del motore modello;
- `fast`: training ridotto per capire se il modello impara segnali predittivi;
- `full`: training completo, da lanciare solo dopo avere valutato `fast`.

La UI permette di avviare `python scripts/model_run_all.py --mode <mode>`, vedere log live, stato delle fasi `train/eval/forward/health`, metriche, top-K analysis, latest forward signals e health report.

Comandi CLI equivalenti:

```bash
python scripts/model_run_all.py --mode smoke
python scripts/model_run_all.py --mode fast
python scripts/model_run_all.py --mode full
```

Non lanciare `full` finche' `fast` non e' stato valutato: `full` usa molti piu' dati e iterazioni, quindi e' piu' lento e va eseguito solo quando metriche, distribuzione segnali e health check sono accettabili.

Log e output:

- log: `FULL_MODEL/logs/`;
- modelli: `FULL_MODEL/models/<mode>/`;
- predizioni: `FULL_MODEL/predictions/<mode>/`;
- segnali: `FULL_MODEL/signals/<mode>/`;
- report: `FULL_MODEL/reports/<mode>/`;
- stato dashboard: `FULL_MODEL/dashboard_state.json`.

La dashboard salva il PID in `FULL_MODEL/logs/dashboard_<mode>.pid`. Il pulsante "Ferma processo" prova prima `terminate`; se il processo non si chiude, usa `kill`. I file parziali non vengono cancellati.

Su VPS puoi accedere alla UI usando Tailscale, SSH port forwarding o un reverse proxy protetto. Non esporre Streamlit pubblicamente senza autenticazione o protezione di rete.
