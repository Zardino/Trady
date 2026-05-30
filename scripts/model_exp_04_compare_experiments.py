#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "FULL_MODEL_EXPERIMENTS"


def load_metrics(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def concentration_score(pred_path: Path) -> tuple[str, float]:
    if not pred_path.exists():
        return "", 1.0
    data_root = ROOT / "FULL_DATASET"
    pred = pd.read_parquet(pred_path, columns=["Date", "ticker", "daily_rank"])
    top20 = pred[pred["daily_rank"] <= 20].copy()
    uni = pd.read_csv(data_root / "universe" / "sp500_current_constituents.csv")
    meta = uni[["ticker_yfinance", "sector"]].rename(columns={"ticker_yfinance": "ticker"})
    top20 = top20.merge(meta, on="ticker", how="left")
    share = top20["sector"].value_counts(normalize=True)
    if share.empty:
        return "", 1.0
    return str(share.index[0]), float(share.iloc[0])


def main() -> int:
    (EXP / "reports").mkdir(parents=True, exist_ok=True)
    rows = []
    variant_dirs = sorted([p for p in (EXP / "reports").iterdir() if p.is_dir()])
    for report_dir in variant_dirs:
        metrics = load_metrics(report_dir / "metrics.json")
        if not metrics or metrics.get("failed"):
            rows.append({
                "experiment": report_dir.name,
                "type": "variant",
                "failed": True,
                "error": metrics.get("error", "missing metrics"),
            })
            continue
        topk_path = report_dir / "topk_test_analysis.csv"
        topk = pd.read_csv(topk_path) if topk_path.exists() else pd.DataFrame()
        top20 = topk[topk["k"] == 20].iloc[0].to_dict() if len(topk[topk["k"] == 20]) else {}
        sector, sector_share = concentration_score(EXP / "predictions" / report_dir.name / "test_predictions.parquet")
        rows.append({
            "experiment": report_dir.name,
            "type": "variant",
            "failed": False,
            "daily_spearman": metrics.get("daily_spearman"),
            "global_spearman": metrics.get("global_spearman"),
            "top20_mean_excess_return_5d": top20.get("mean_excess_return_5d"),
            "top20_mean_future_return_5d": top20.get("mean_future_return_5d"),
            "top20_win_rate": top20.get("win_rate"),
            "buy_mean_excess_return_5d": metrics.get("buy_mean_excess_return_5d"),
            "buy_win_rate": metrics.get("buy_win_rate"),
            "largest_top20_sector": sector,
            "largest_top20_sector_share": sector_share,
        })

    baseline_path = EXP / "reports" / "baseline_comparison.csv"
    if baseline_path.exists():
        base = pd.read_csv(baseline_path)
        for _, r in base[base["k"] == 20].iterrows():
            rows.append({
                "experiment": r["baseline"],
                "type": "baseline",
                "failed": False,
                "daily_spearman": None,
                "global_spearman": None,
                "top20_mean_excess_return_5d": r["mean_excess_return_5d"],
                "top20_mean_future_return_5d": r["mean_future_return_5d"],
                "top20_win_rate": r["win_rate"],
                "buy_mean_excess_return_5d": r["mean_excess_return_5d"],
                "buy_win_rate": r["win_rate"],
                "largest_top20_sector": "",
                "largest_top20_sector_share": None,
            })

    leaderboard = pd.DataFrame(rows)
    if not leaderboard.empty:
        leaderboard["score_rank"] = (
            leaderboard["top20_mean_excess_return_5d"].fillna(-999) * 1000
            + leaderboard["daily_spearman"].fillna(0) * 10
            + leaderboard["top20_win_rate"].fillna(0)
            - (leaderboard["largest_top20_sector_share"].fillna(0) > 0.45).astype(float) * 0.1
        )
        leaderboard = leaderboard.sort_values(["failed", "score_rank"], ascending=[True, False])
    leaderboard.to_csv(EXP / "reports" / "experiment_leaderboard.csv", index=False)

    best = leaderboard[leaderboard["failed"] == False].head(1).to_dict("records")
    best_row = best[0] if best else {}
    fast_row = leaderboard[leaderboard["experiment"] == "fast_predicted_excess_return_5d"].head(1).to_dict("records")
    best_baseline = leaderboard[(leaderboard["type"] == "baseline") & (leaderboard["failed"] == False)].head(1).to_dict("records")
    variants = leaderboard[(leaderboard["type"] == "variant") & (leaderboard["failed"] == False)]
    best_variant = variants.head(1).to_dict("records")
    summary = [
        "# Experiment Summary",
        "",
        f"- Best overall: {best_row.get('experiment')} top20 excess={best_row.get('top20_mean_excess_return_5d')}",
        f"- Best baseline: {best_baseline[0].get('experiment') if best_baseline else 'none'}",
        f"- Best variant: {best_variant[0].get('experiment') if best_variant else 'none'}",
        "",
        "## Current Fast Model",
        "- Il modello fast attuale non e' ancora robusto: daily Spearman test negativo e top20 excess negativo.",
        "- Non conviene lanciare full se una variante/baseline non mostra stabilita' migliore.",
        "",
        "## Recommendation",
    ]
    if best_variant and best_variant[0].get("top20_mean_excess_return_5d", -1) > 0 and best_variant[0].get("daily_spearman", -1) > 0:
        summary.append(f"- Variante candidata: {best_variant[0]['experiment']}. Si puo' considerare un fast piu' ampio prima del full.")
    else:
        summary.append("- Non lanciare full ancora: migliorare target/scoring o passare a ranking/classifier con validazione piu' stabile.")
    summary.extend([
        "",
        "## Leaderboard",
        leaderboard.to_csv(index=False).strip(),
    ])
    (EXP / "reports" / "experiment_summary.md").write_text("\n".join(summary), encoding="utf-8")
    print("experiment comparison written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
