#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from risk_phase5_2_utils import PHASE5_2_ROOT, config, ensure_dirs, load_context, log, official_champion, save_chart, save_variant, simulate_variant, write_json


VARIANTS = [
    ("MODEL_ONLY_NO_REGIME", "champion", False, "topn", 1, 1),
    ("REGIME_ONLY_EQUAL_WEIGHT", "random", True, "all", 1, 2),
    ("REGIME_ONLY_RANDOM_TOP20", "random", True, "topn", 1, 3),
    ("RANDOM_NO_REGIME", "random", False, "topn", 1, 4),
    ("EQUAL_WEIGHT_NO_REGIME", "random", False, "all", 1, 5),
    ("INVERTED_MODEL_WITH_REGIME", "inverted", True, "topn", 1, 6),
    ("LAGGED_1D_WITH_REGIME", "lagged", True, "topn", 1, 7),
    ("LAGGED_5D_WITH_REGIME", "lagged", True, "topn", 5, 8),
    ("BOTTOM20_WITH_REGIME", "bottom20", True, "topn", 1, 9),
]


def judgment(df: pd.DataFrame, official_return: float) -> tuple[str, list[str]]:
    warnings = []
    random_cap = float(df.loc[df["variant"] == "REGIME_ONLY_RANDOM_TOP20", "percentage_of_official_champion_return"].iloc[0])
    regime_cap = float(df.loc[df["variant"] == "REGIME_ONLY_EQUAL_WEIGHT", "percentage_of_official_champion_return"].iloc[0])
    inverted_cap = float(df.loc[df["variant"] == "INVERTED_MODEL_WITH_REGIME", "percentage_of_official_champion_return"].iloc[0])
    model_only = float(df.loc[df["variant"] == "MODEL_ONLY_NO_REGIME", "total_return"].iloc[0])
    if random_cap > 0.70:
        warnings.append("Random Top20 + regime captures over 70% of champion.")
    if regime_cap > 0.70:
        warnings.append("Regime equal-weight captures over 70% of champion.")
    if inverted_cap > 0.35:
        warnings.append("Inverted/bottom ranking performs materially well.")
    if random_cap > 0.70 or regime_cap > 0.70:
        return "MODEL_VALUE_UNCLEAR", warnings
    if inverted_cap > 0.50:
        return "MODEL_VALUE_UNCLEAR", warnings
    if random_cap < 0.25 and regime_cap < 0.25 and inverted_cap < 0.20 and model_only > official_return:
        return "MODEL_ADDS_STRONG_VALUE", warnings
    if random_cap < 0.40 and regime_cap < 0.40:
        return "MODEL_ADDS_MODERATE_VALUE", warnings
    return "MODEL_ADDS_WEAK_VALUE", warnings


def main() -> int:
    ensure_dirs()
    log("START fixed model vs regime ablation", "risk_23_fixed_model_vs_regime_ablation.log")
    cfg = config()
    ctx = load_context(cfg)
    eq0, tr0, pos0, m0 = official_champion()
    m0["variant"] = "CHAMPION_OFFICIAL"
    official_return = float(m0["total_return"])
    official_sharpe = float(m0["sharpe"])
    save_variant("CHAMPION_OFFICIAL", eq0, tr0, pos0, m0)
    rows = [m0]
    champion_returns = eq0["period_return"].reset_index(drop=True)
    for name, rank, regime, selection, lag, seed in VARIANTS:
        eq, tr, pos, m = simulate_variant(ctx, name, rank, regime=regime, selection_mode=selection, lag=lag, seed=seed)
        m["percentage_of_official_champion_return"] = float(m["total_return"] / official_return)
        m["percentage_of_official_champion_sharpe"] = float(m["sharpe"] / official_sharpe) if official_sharpe else None
        m["alpha_proxy_vs_SPY"] = m.get("excess_vs_spy")
        if len(eq) == len(champion_returns):
            m["correlation_vs_champion"] = float(eq["period_return"].reset_index(drop=True).corr(champion_returns))
        save_variant(name, eq, tr, pos, m)
        rows.append(m)
    df = pd.DataFrame(rows)
    if "percentage_of_official_champion_return" not in df:
        df["percentage_of_official_champion_return"] = None
    df.loc[df["variant"] == "CHAMPION_OFFICIAL", "percentage_of_official_champion_return"] = 1.0
    df.loc[df["variant"] == "CHAMPION_OFFICIAL", "percentage_of_official_champion_sharpe"] = 1.0
    df.to_csv(PHASE5_2_ROOT / "tables" / "fixed_model_vs_regime_ablation.csv", index=False)
    j, warnings = judgment(df, official_return)
    audit = {
        "judgment": j,
        "warnings": warnings,
        "official_champion_return": official_return,
        "random_top20_regime_capture": float(df.loc[df["variant"] == "REGIME_ONLY_RANDOM_TOP20", "percentage_of_official_champion_return"].iloc[0]),
        "regime_equal_weight_capture": float(df.loc[df["variant"] == "REGIME_ONLY_EQUAL_WEIGHT", "percentage_of_official_champion_return"].iloc[0]),
        "inverted_capture": float(df.loc[df["variant"] == "INVERTED_MODEL_WITH_REGIME", "percentage_of_official_champion_return"].iloc[0]),
        "reliability": "official champion baseline, variants recomputed with phase4-compatible engine",
    }
    write_json(audit, PHASE5_2_ROOT / "audit" / "fixed_model_value_judgment.json")
    save_chart(df, "variant", ["total_return", "sharpe", "max_drawdown"], PHASE5_2_ROOT / "charts" / "fixed_model_vs_regime_ablation.png", "Fixed model vs regime ablation")
    report = ["# Fixed Model vs Regime Ablation", "", f"Judgment: {j}", "", json.dumps(audit, indent=2), "", "```csv", df.to_csv(index=False).strip(), "```"]
    (PHASE5_2_ROOT / "reports" / "fixed_model_vs_regime_ablation_report.md").write_text("\n".join(report), encoding="utf-8")
    log(f"DONE fixed model vs regime ablation {j}", "risk_23_fixed_model_vs_regime_ablation.log")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
