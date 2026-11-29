from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr


def analyze(run_dir: str | Path, out_dir: str | Path) -> pd.DataFrame:
    run_dir = Path(run_dir)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    frame = pd.read_csv(run_dir / "window_records.csv")
    frozen = frame[frame.method == "Frozen"][
        ["scenario", "stream_seed", "window", "eval_recall", "eval_p95_ms"]
    ].rename(
        columns={"eval_recall": "frozen_recall", "eval_p95_ms": "frozen_p95_ms"}
    )
    monitor = frame[frame.method == "SHIFT-Maint"][
        ["scenario", "stream_seed", "window", "risk", "query_shift"]
    ].rename(columns={"window": "monitor_window"})
    merged = frozen.merge(
        monitor,
        left_on=["scenario", "stream_seed", "window"],
        right_on=["scenario", "stream_seed", "monitor_window"],
        validate="one_to_one",
    )
    next_q = frozen.copy()
    next_q["window"] -= 1
    next_q = next_q.rename(
        columns={
            "frozen_recall": "next_recall",
            "frozen_p95_ms": "next_p95_ms",
        }
    )
    pairs = merged.merge(
        next_q, on=["scenario", "stream_seed", "window"], validate="one_to_one"
    )
    pairs["next_p95_change_pct"] = 100.0 * (
        pairs["next_p95_ms"] / pairs["frozen_p95_ms"].replace(0, np.nan) - 1.0
    )
    pairs["next_recall_drop_pp"] = 100.0 * (
        pairs["frozen_recall"] - pairs["next_recall"]
    )
    rows = []
    for (scenario, seed), group in pairs.groupby(["scenario", "stream_seed"]):
        for target in ["next_p95_change_pct", "next_recall_drop_pp"]:
            for feature in ["risk", "query_shift"]:
                pair = group[[feature, target]].dropna()
                if len(pair) < 6 or pair[feature].nunique() < 2 or pair[target].nunique() < 2:
                    rho = np.nan
                else:
                    rho = float(spearmanr(pair[feature], pair[target]).statistic)
                rows.append(
                    {
                        "scenario": scenario,
                        "seed": seed,
                        "feature": feature,
                        "target": target,
                        "n": len(pair),
                        "spearman_rho": rho,
                    }
                )
    correlations = pd.DataFrame(rows)
    correlations.to_csv(out / "risk_predictive_correlations.csv", index=False)
    summary = (
        correlations.groupby(["scenario", "feature", "target"], as_index=False)
        .agg(seeds=("seed", "count"), median_rho=("spearman_rho", "median"))
    )
    summary.to_csv(out / "risk_predictive_summary.csv", index=False)
    pairs.to_csv(out / "risk_prediction_pairs.csv", index=False)
    return summary

