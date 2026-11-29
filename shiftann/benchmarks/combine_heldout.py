from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from .combine import (
    maintenance_effect,
    make_figures,
    paired,
    prediction_analysis,
    summarize,
)


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-combine-heldout")
    parser.add_argument("--root", default="results/bench-v12/heldout")
    parser.add_argument("--out", default="reports/data/bench-v12")
    args = parser.parse_args()
    frame = pd.read_csv(Path(args.root) / "window_records.csv")
    frame["benchmark"] = frame.dataset.map(
        {"sift": "SIFT1M", "glove": "GloVe-1.2M"}
    )
    frame["timing_protocol"] = "six-workers-four-threads"
    frame["source_run"] = "heldout-seed48"
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out / "combined_windows.csv", index=False)
    seed, aggregate = summarize(frame)
    seed.to_csv(out / "seed_summary.csv", index=False)
    aggregate.to_csv(out / "aggregate_summary.csv", index=False)
    paired_frame = paired(seed)
    paired_frame.to_csv(out / "paired_to_frozen.csv", index=False)
    (
        paired_frame.groupby(
            ["benchmark", "scenario", "method", "timing_protocol"],
            as_index=False,
        )
        .agg(
            seeds=("workload_seed", "nunique"),
            recall_delta_pp=("recall_delta_pp", "median"),
            p95_delta_pct=("p95_delta_pct", "median"),
            serving_cpu_delta_pct=("serving_cpu_delta_pct", "median"),
        )
        .to_csv(out / "paired_summary.csv", index=False)
    )
    prediction_analysis(frame).to_csv(out / "prediction_analysis.csv", index=False)
    effects = maintenance_effect(frame)
    effects.to_csv(out / "maintenance_effects.csv", index=False)
    if len(effects):
        (
            effects.groupby(["benchmark", "scenario", "method"], as_index=False)
            .agg(
                calls=("window", "size"),
                next_p95_improved_rate=(
                    "next_p95_ratio",
                    lambda x: float((x < 1.0).mean()),
                ),
                next_p95_ratio_median=("next_p95_ratio", "median"),
                next_recall_delta_pp_median=("next_recall_delta_pp", "median"),
            )
        ).to_csv(out / "maintenance_effect_summary.csv", index=False)
    make_figures(frame, aggregate, out)
    (out / "manifest.json").write_text(
        json.dumps(
            {
                "records": len(frame),
                "seed": 48,
                "methods": sorted(frame.method.unique().tolist()),
            },
            indent=2,
        )
    )
    print(out)


if __name__ == "__main__":
    main()
