#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from risk_phase5_utils import PHASE5_ROOT, config, ensure_phase5_dirs, load_context, log_event, save_chart, simulate_variant, write_json


def main() -> int:
    ensure_phase5_dirs()
    log_event("START model vs regime ablation", "risk_16_model_vs_regime_ablation.log")
    cfg = config()
    ctx = load_context(cfg)
    variants = [
        ("CHAMPION_FULL", "champion", "ma100_ma200", "topn", 1),
        ("MODEL_ONLY_NO_REGIME", "champion", "none", "topn", 2),
        ("REGIME_ONLY_EQUAL_WEIGHT", "random", "ma100_ma200", "all", 3),
        ("REGIME_ONLY_RANDOM_TOP20", "random", "ma100_ma200", "topn", 4),
        ("RANDOM_NO_REGIME", "random", "none", "topn", 5),
        ("EQUAL_WEIGHT_NO_REGIME", "random", "none", "all", 6),
        ("INVERTED_MODEL_WITH_REGIME", "inverted", "ma100_ma200", "topn", 7),
        ("LAGGED_1D_WITH_REGIME", "lagged", "ma100_ma200", "topn", 8),
        ("LAGGED_5D_WITH_REGIME", "lagged", "ma100_ma200", "topn", 9),
        ("BOTTOM20_WITH_REGIME", "bottom20", "ma100_ma200", "topn", 10),
    ]
    rows = []
    champion_returns = None
    for name, rank, regime, selection, seed in variants:
        lag = 5 if "5D" in name else 1
        eq, tr, _, m = simulate_variant(ctx, name, rank, regime, selection, seed=seed, lag=lag)
        if name == "CHAMPION_FULL":
            champion_returns = eq["period_return"].reset_index(drop=True)
        if champion_returns is not None and len(eq) == len(champion_returns):
            m["correlation_vs_champion"] = float(eq["period_return"].reset_index(drop=True).corr(champion_returns))
        rows.append(m)
    df = pd.DataFrame(rows)
    champ = df[df["variant"] == "CHAMPION_FULL"].iloc[0]
    df["percentage_of_champion_return"] = df["total_return"] / champ["total_return"]
    df["percentage_of_champion_sharpe"] = df["sharpe"] / champ["sharpe"]
    df["beta_vs_spy_proxy"] = df["annualized_volatility"] / champ["annualized_volatility"]
    df["alpha_proxy_vs_spy"] = df["excess_vs_spy"]
    df.to_csv(PHASE5_ROOT / "tables" / "model_vs_regime_ablation.csv", index=False)
    random_regime = df[df["variant"] == "REGIME_ONLY_RANDOM_TOP20"].iloc[0]
    model_only = df[df["variant"] == "MODEL_ONLY_NO_REGIME"].iloc[0]
    inverted = df[df["variant"] == "INVERTED_MODEL_WITH_REGIME"].iloc[0]
    lag1 = df[df["variant"] == "LAGGED_1D_WITH_REGIME"].iloc[0]
    gap_random = (champ["total_return"] - random_regime["total_return"]) / max(abs(champ["total_return"]), 1e-9)
    if inverted["total_return"] > champ["total_return"] * 0.50:
        judgment = "MODEL_VALUE_UNCLEAR"
    elif gap_random >= 0.50 and model_only["total_return"] > 0.50:
        judgment = "MODEL_ADDS_STRONG_VALUE"
    elif gap_random >= 0.25:
        judgment = "MODEL_ADDS_MODERATE_VALUE"
    elif gap_random >= 0.10:
        judgment = "MODEL_ADDS_WEAK_VALUE"
    else:
        judgment = "MODEL_DOES_NOT_ADD_VALUE"
    audit = {"judgment": judgment, "gap_vs_random_regime": float(gap_random), "inverted_return": float(inverted["total_return"]), "lagged_1d_capture": float(lag1["total_return"] / champ["total_return"])}
    write_json(audit, PHASE5_ROOT / "audit" / "model_value_judgment.json")
    save_chart(df.reset_index().rename(columns={"index": "idx"}), "idx", ["total_return", "sharpe", "max_drawdown"], PHASE5_ROOT / "charts" / "model_vs_regime_ablation.png", "Model vs regime ablation")
    report = ["# Model vs Regime Ablation", "", f"Judgment: {judgment}", "", json.dumps(audit, indent=2), "", "```csv", df.to_csv(index=False).strip(), "```"]
    (PHASE5_ROOT / "reports" / "model_vs_regime_ablation_report.md").write_text("\n".join(report), encoding="utf-8")
    log_event(f"DONE model vs regime judgment={judgment}", "risk_16_model_vs_regime_ablation.log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

