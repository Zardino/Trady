#!/usr/bin/env python3
from __future__ import annotations

import json

import pandas as pd

from risk_phase5_2_utils import PHASE5_2_ROOT, config, ensure_dirs, load_context, log, official_champion, save_chart, save_variant, simulate_variant, write_json


VARIANTS = [
    ("ML_RANKING_NO_REGIME", "champion", False, "topn", 1),
    ("REGIME_ONLY_EQUAL_WEIGHT", "random", True, "all", 2),
    ("REGIME_ONLY_RANDOM_TOP20", "random", True, "topn", 3),
    ("PREVIOUS_DAY_TOP20_WITH_REGIME", "lagged", True, "topn", 4),
    ("INVERTED_RANKING_WITH_REGIME", "inverted", True, "topn", 5),
    ("BOTTOM20_WITH_REGIME", "bottom20", True, "topn", 6),
]


def main() -> int:
    ensure_dirs()
    log("START fixed signal attribution", "risk_21_fixed_signal_attribution.log")
    cfg = config()
    ctx = load_context(cfg)
    eq0, tr0, pos0, m0 = official_champion()
    m0["variant"] = "CHAMPION_OFFICIAL"
    save_variant("CHAMPION_OFFICIAL", eq0, tr0, pos0, m0)
    rows = [m0]
    champion_returns = eq0["period_return"].reset_index(drop=True)
    champion_return = float(m0["total_return"])
    for name, rank, regime, selection, seed in VARIANTS:
        eq, tr, pos, m = simulate_variant(ctx, name, rank, regime=regime, selection_mode=selection, seed=seed)
        if len(eq) == len(champion_returns):
            m["correlation_vs_champion"] = float(eq["period_return"].reset_index(drop=True).corr(champion_returns))
        else:
            m["correlation_vs_champion"] = None
        m["percentage_of_official_champion_return"] = float(m["total_return"] / champion_return) if champion_return else None
        save_variant(name, eq, tr, pos, m)
        rows.append(m)
    df = pd.DataFrame(rows)
    df.to_csv(PHASE5_2_ROOT / "tables" / "fixed_signal_attribution_metrics.csv", index=False)
    random_row = df[df["variant"] == "REGIME_ONLY_RANDOM_TOP20"].iloc[0]
    regime_row = df[df["variant"] == "REGIME_ONLY_EQUAL_WEIGHT"].iloc[0]
    prev_row = df[df["variant"] == "PREVIOUS_DAY_TOP20_WITH_REGIME"].iloc[0]
    inverted_row = df[df["variant"] == "INVERTED_RANKING_WITH_REGIME"].iloc[0]
    audit = {
        "official_champion_return": champion_return,
        "official_champion_source": "official_phase3_phase4",
        "random_top20_regime_capture": float(random_row["total_return"] / champion_return),
        "regime_equal_weight_capture": float(regime_row["total_return"] / champion_return),
        "previous_day_capture": float(prev_row["total_return"] / champion_return),
        "inverted_capture": float(inverted_row["total_return"] / champion_return),
        "attribution_status": "FIXED_USES_OFFICIAL_BASELINE",
    }
    write_json(audit, PHASE5_2_ROOT / "audit" / "fixed_signal_attribution_audit.json")
    save_chart(df, "variant", ["total_return", "sharpe", "max_drawdown"], PHASE5_2_ROOT / "charts" / "fixed_signal_attribution_comparison.png", "Fixed signal attribution")
    report = [
        "# Fixed Signal Attribution",
        "",
        f"Official champion return: {champion_return:.6f}",
        f"Random Top20 + regime capture: {audit['random_top20_regime_capture']:.2%}",
        f"Regime equal-weight capture: {audit['regime_equal_weight_capture']:.2%}",
        f"Previous day capture: {audit['previous_day_capture']:.2%}",
        f"Inverted capture: {audit['inverted_capture']:.2%}",
        "",
        "CHAMPION_OFFICIAL is read from Phase 3/4 and is not re-simulated.",
        "",
        "```csv",
        df.to_csv(index=False).strip(),
        "```",
    ]
    (PHASE5_2_ROOT / "reports" / "fixed_signal_attribution_report.md").write_text("\n".join(report), encoding="utf-8")
    log("DONE fixed signal attribution", "risk_21_fixed_signal_attribution.log")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
