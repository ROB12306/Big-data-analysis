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


KEY = ["Frozen", "GrowthScan", "SHIFT-Budget", "SHIFT-Router"]
BASELINES = [
    "PeriodicLocal",
    "PeriodicFull",
    "DeDrift",
    "SPFresh-LIRE",
    "Ada-IVF",
    "Quake-Cost",
]


def canonicalize(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["benchmark"] = out.dataset.map(
        {"sift": "SIFT1M", "glove": "GloVe-1.2M"}
    )
    out.loc[out.scenario == "CANDOR", "benchmark"] = "CANDOR-Bench"
    return out


def load(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    for column in ("adaptive_prune", "update_topk_share", "build_cpu_s"):
        if column not in frame:
            frame[column] = False if column == "adaptive_prune" else float("nan")
    return frame


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-combine-router")
    parser.add_argument("--root", default="results/bench-v8")
    parser.add_argument("--candor-root", default="results/bench-v9/candor")
    parser.add_argument("--candor-key-root", default="results/bench-v11/candor")
    parser.add_argument("--baseline", default="reports/data/bench-v3/combined_windows.csv")
    parser.add_argument("--out", default="reports/data/bench-v8")
    args = parser.parse_args()
    root = Path(args.root)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    frames = []
    for name, path, protocol in [
        ("sift", root / "sift" / "window_records.csv", "six-workers-four-threads"),
        ("glove", root / "glove" / "window_records.csv", "six-workers-four-threads"),
    ]:
        frame = load(path)
        frame = frame[frame.method.isin(KEY)].copy()
        frame["timing_protocol"] = protocol
        frame["source_run"] = name
        frames.append(canonicalize(frame))

    candor_key = load(Path(args.candor_key_root) / "window_records.csv")
    candor_key["timing_protocol"] = "one-worker-eight-threads"
    candor_key["source_run"] = "candor-v11"
    candor_key = canonicalize(candor_key)
    frames.append(candor_key)

    candor_baseline = load(Path(args.candor_root) / "window_records.csv")
    candor_baseline = candor_baseline[
        ~candor_baseline.method.isin(candor_key.method.unique())
    ]
    candor_baseline["timing_protocol"] = "one-worker-eight-threads"
    candor_baseline["source_run"] = "candor-v9-baselines"
    frames.append(canonicalize(candor_baseline))

    baseline = pd.read_csv(args.baseline)
    baseline = baseline[baseline.benchmark != "CANDOR-Bench"]
    baseline = baseline[baseline.method.isin(BASELINES)].copy()
    frames.append(baseline)
    frame = pd.concat(frames, ignore_index=True)
    frame = frame.drop_duplicates(
        ["benchmark", "scenario", "workload_seed", "method", "window"]
    )
    frame.to_csv(out / "combined_windows.csv", index=False)

    seed, aggregate = summarize(frame)
    seed.to_csv(out / "seed_summary.csv", index=False)
    aggregate.to_csv(out / "aggregate_summary.csv", index=False)
    paired_frame = paired(seed)
    paired_frame.to_csv(out / "paired_to_frozen.csv", index=False)
    paired_summary = (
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
        .sort_values(["benchmark", "scenario", "method"])
    )
    paired_summary.to_csv(out / "paired_summary.csv", index=False)
    prediction = prediction_analysis(frame)
    prediction.to_csv(out / "prediction_analysis.csv", index=False)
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
                maintenance_cpu_median_s=("maintenance_cpu_s", "median"),
            )
            .sort_values(["benchmark", "scenario", "method"])
        ).to_csv(out / "maintenance_effect_summary.csv", index=False)
    make_figures(frame, aggregate, out)
    (out / "manifest.json").write_text(
        json.dumps(
            {
                "records": len(frame),
                "methods": sorted(frame.method.unique().tolist()),
                "workloads": int(
                    frame.groupby(
                        ["benchmark", "scenario", "workload_seed"]
                    ).ngroups
                ),
            },
            indent=2,
        )
    )
    print(out)


if __name__ == "__main__":
    main()
