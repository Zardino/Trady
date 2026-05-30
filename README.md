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

Download completo:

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

## Anti Rate Limit

La pipeline usa:

- sleep con jitter;
- retry con backoff esponenziale;
- cooldown su errori tipo 429;
- manifest per resume;
- scaricamento sequenziale di default;
- `--max-workers` basso di default.

Per SEC la velocita' e' mantenuta conservativa. Per Nasdaq non viene fatto scraping aggressivo: gli earnings sono best effort via yfinance; se non disponibili, il fallimento viene loggato senza bloccare il resto.

## Pipeline Modello e Risk

Il training del Signal Engine e le fasi di validazione/risk si lanciano da CLI:

```bash
python scripts/model_run_all.py --mode smoke   # verifica veloce end-to-end
python scripts/model_run_all.py --mode fast    # training ridotto
python scripts/model_run_all.py --mode full    # training completo (lento)
```

Non lanciare `full` finche' `fast` non e' stato valutato: `full` usa molti piu' dati e iterazioni. Output in `FULL_MODEL/` (`models/`, `predictions/`, `signals/`, `reports/`, `logs/`).

## Limiti Noti

- FRED richiede una API key gratuita.
- Earnings dates gratuite possono essere incomplete o limitate.
- SEC raw JSON non viene trasformato in feature in questa fase.
- I fondamentali vanno allineati in modo causale in una fase successiva, usando date di pubblicazione/filing.
- Il dataset corrente puo' avere survivorship bias se i ticker in `AZIONI/` sono solo costituenti attuali.
- Questa pipeline prepara i dati; training e backtest sono volutamente esclusi.
