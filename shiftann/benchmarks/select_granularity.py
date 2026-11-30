"""Select the cheapest (nlist, nprobe) pair that meets a recall floor.

The granularity sweep records worst-window recall and search CPU for several
flat-IVF configurations.  This utility turns the sweep into a deployment table:
for each workload, keep only configurations whose minimum window recall meets
the target, then choose the one with the lowest search CPU.  The 512-list row is
reported alongside the winner so the effect of granularity is explicit.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def select(frame: pd.DataFrame, target: float) -> pd.DataFrame:
    rows = []
    for (dataset, scenario), group in frame.groupby(["dataset", "scenario"]):
        feasible = group[group.recall_min >= target].copy()
        if feasible.empty:
            rows.append(
                {
                    "dataset": dataset,
                    "scenario": scenario,
                    "status": "no_config_meets_target",
                }
            )
            continue
        best = feasible.sort_values(
            ["search_cpu_s", "nlist", "nprobe"], kind="stable"
        ).iloc[0]
        base = feasible[feasible.nlist == 512].sort_values(
            ["search_cpu_s", "nprobe"], kind="stable"
        )
        base = base.iloc[0] if len(base) else None
        rows.append(
            {
                "dataset": dataset,
                "scenario": scenario,
                "status": "ok",
                "target": target,
                "nlist": int(best.nlist),
                "nprobe": int(best.nprobe),
                "recall_mean": best.recall_mean,
                "recall_min": best.recall_min,
                "search_cpu_s": best.search_cpu_s,
                "qps_mean": best.qps_mean,
                "base_nlist": 512 if base is not None else None,
                "base_nprobe": int(base.nprobe) if base is not None else None,
                "base_recall_min": base.recall_min if base is not None else None,
                "base_search_cpu_s": base.search_cpu_s if base is not None else None,
                "cpu_change_pct": (
                    100.0 * (best.search_cpu_s / base.search_cpu_s - 1.0)
                    if base is not None
                    else None
                ),
                "qps_change_pct": (
                    100.0 * (best.qps_mean / base.qps_mean - 1.0)
                    if base is not None
                    else None
                ),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-select-granularity")
    parser.add_argument(
        "--summary",
        default="reports/data/bench-v27/partition_granularity_summary.csv",
    )
    parser.add_argument("--target", type=float, default=0.99)
    parser.add_argument("--out", default="reports/data/bench-v27/selection.csv")
    args = parser.parse_args()
    frame = pd.read_csv(args.summary)
    table = select(frame, args.target)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out, index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
