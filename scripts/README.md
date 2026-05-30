# scripts/ — Indice

Tutti gli entry point del progetto sono in questa cartella (flat). I file **non** sono
spostati in sottocartelle di proposito: i runner invocano i sotto-script via
`ROOT/"scripts"/"<nome>.py"`, gli script si importano a vicenda come moduli
(`from full_data_utils import ...`) e ~22 calcolano la root con
`Path(__file__).resolve().parents[1]`. Spostarli romperebbe il motore. L'organizzazione
è quindi data dalla **convenzione di naming** documentata qui sotto.

Convenzione: `<famiglia>_<NN>_<descrizione>.py` per le fasi numerate, `<famiglia>_run_all.py`
per gli orchestratori, `<famiglia>_*_utils.py` / `*_signal_builder.py` / `*_config.py` per i moduli condivisi.

## Moduli condivisi (importati, non eseguiti)
| File | Usato da |
|------|----------|
| `full_data_utils.py` | pipeline `full_*` (build dataset) |
| `download_utils.py`, `ticker_download_utils.py` | pipeline dati aggiuntivi `00_*–10_*` e download per-ticker |
| `model_signal_builder.py` | FULL_MODEL (`model_*`) |
| `classifier_signal_builder.py` | FULL_MODEL_CLASSIFIER (`classifier_*`) |
| `serious_model_utils.py` | SERIOUS_MODEL (`serious_*`) |
| `risk_model_utils.py` | risk managed (`risk_00–03`) |
| `risk_phase4_utils.py` | Phase 4 (`risk_07–11`) |
| `risk_phase5_utils.py`, `risk_phase5_2_utils.py` | Phase 5 / 5.2 |
| `risk_phase6_utils.py`, `risk_phase6b_utils.py` | Phase 6 / 6B |
| `test10_config.py` | harness test10 |

## 1. Acquisizione dati aggiuntivi → `DATI_AGGIUNTIVI/`
Pipeline legacy/best-effort. Runner: `09_download_all_missing_data.py` (+ `08`/`10` audit/validate).
`00_audit_existing_data.py`, `01_…06_…07_build_market_breadth.py`, `09_…`, `10_validate_additional_data.py`.
Bulk per-ticker standalone: `../download_all_tickers_to_parquet.py` → `AZIONI/`.

## 2. Costruzione dataset ML → `FULL_DATASET/`
**Runner:** `full_run_all.py` (16 fasi).
`full_00_prepare … full_15_final_health_check.py`: universo S&P500 → download equity/market/sector/macro/SEC/earnings/breadth → combine → targets → features → split train/val/test/forward → health check.

## 3. FULL_MODEL — signal engine ibrido → `FULL_MODEL/`
**Runner:** `model_run_all.py --mode {smoke,fast,full}`.
`model_00_train_signal_engine.py`, `model_01_evaluate…`, `model_02_generate_forward_signals.py`, `model_03_model_health_check.py`.

## 4. FULL_MODEL_CLASSIFIER — classifier puro → `FULL_MODEL_CLASSIFIER/`
**Runner:** `classifier_run_all.py --mode {smoke,fast,full}`.
`classifier_00_train.py`, `classifier_01_evaluate.py`, `classifier_02_generate_forward_signals.py`, `classifier_03_health_check.py`.

## 5. Esperimenti / ricerca → `FULL_MODEL_EXPERIMENTS/`
**Runner:** `model_exp_run_all.py`. `model_exp_00…04` (diagnosi fast, baselines, ranking variants, leaderboard).

## 6. SERIOUS_MODEL — pipeline champion → `SERIOUS_MODEL/`
**Runner:** `serious_run_all.py`.
`serious_00_audit … serious_06_paper_trading_readiness.py`: audit → candidati A/B/C/D/F → selezione champion (fallback baseline classifier) → segnali → backtest → confronto → readiness.

## 7. Risk overlay e validazione → `SERIOUS_RISK_*`
| Fase | Runner | Script | Output |
|------|--------|--------|--------|
| Risk Managed (gen-1) | `risk_run_all.py` | `risk_00–03` | `SERIOUS_RISK_MANAGED/` |
| Phase 3 (regime/turnover) | `risk_phase3_run_all.py` | `risk_04–06` | `SERIOUS_RISK_PHASE3/` |
| Phase 4 (anti-leakage/robustness) | `risk_phase4_run_all.py` | `risk_07–11` | `SERIOUS_RISK_PHASE4/` |
| Phase 5 (PIT audit/attribution) | `risk_phase5_run_all.py` | `risk_12–17` | `SERIOUS_RISK_PHASE5/` |
| Phase 5.1 (reconciliation) | `risk_phase5_1_run_all.py` | `risk_18–20` | `SERIOUS_RISK_PHASE5_1/` |
| Phase 5.2 (attribution fixed) | `risk_phase5_2_run_all.py` | `risk_21–24` | `SERIOUS_RISK_PHASE5_2/` |
| Phase 6 (build PIT universe) | `risk_phase6_run_all.py` | `risk_25–28` | `SERIOUS_RISK_PHASE6/` |
| Phase 6B (free PIT cross-source) | `risk_phase6b_run_all.py` | `risk_29–34` | `SERIOUS_RISK_PHASE6B_FREE_PIT/` |

## 8. Harness test (10 ticker)
**Runner:** `test10_run_all.py`. `test10_00…14_*` riproducono la build dataset su 10 ticker.
NB: i dati di output (`TEST_10_TICKER/`) sono stati eliminati; gli script restano e li rigenerano.
