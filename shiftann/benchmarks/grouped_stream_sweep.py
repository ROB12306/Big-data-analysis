from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import numpy as np
import pandas as pd

from shiftann.data import recall_at_k

from .ivf import DynamicIVF
from .workloads import (
    BenchmarkSpec,
    build_candor_sift_workload,
    build_prepared_workload,
    load_or_compute_truth,
)


def measure(fn):
    start_cpu = process_time_ns()
    start_wall = perf_counter_ns()
    value = fn()
    return (
        value,
        (process_time_ns() - start_cpu) / 1e9,
        (perf_counter_ns() - start_wall) / 1e6,
    )


def spec_for(dataset: str, scenario: str, seed: int) -> BenchmarkSpec:
    if dataset == "candor":
        return BenchmarkSpec(
            name="final-candor-sift",
            dataset="sift",
            scenario="CANDOR",
            seed=seed,
            windows=9,
            initial_size=50_000,
            inserts_per_window=100_000,
            online_per_window=600,
            eval_queries=300,
            hotspot_fraction=0.95,
            drift_start=1,
            eval_pool="test",
            nlist=512,
            nprobes=[8, 12, 16, 24, 32, 48, 64],
            target_recall=0.90,
            calibration_queries=300,
            candor_initial=50_000,
            candor_step=100_000,
        )
    return BenchmarkSpec(
        name=f"heldout-{dataset}-{scenario}",
        dataset=dataset,
        scenario=scenario,
        seed=seed,
        windows=12,
        initial_size=650_000 if dataset == "sift" else 850_000,
        inserts_per_window=10_000,
        online_per_window=600,
        eval_queries=300,
        hotspot_fraction=0.95,
        drift_start=6,
        eval_pool="test",
        nlist=512,
        nprobes=[8, 9, 10, 11, 12, 16] if dataset == "sift" else [32, 48, 64, 80, 96, 128],
        target_recall=0.90,
        calibration_queries=300,
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-grouped-stream-sweep")
    parser.add_argument("--dataset", choices=["sift", "glove", "candor"], required=True)
    parser.add_argument("--scenarios", nargs="+", default=["S3", "S5"])
    parser.add_argument("--seed", type=int, default=48)
    parser.add_argument("--probes", nargs="+", type=int, required=True)
    parser.add_argument("--root", default="data")
    parser.add_argument("--truth-root", default="results/bench-v12/heldout/_truth")
    parser.add_argument("--candor-truth-root", default="results/bench-v9/candor/_truth")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--out", default="reports/data/bench-v24")
    parser.add_argument("--target", type=float, default=0.99)
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    all_rows = []
    for scenario in args.scenarios:
        spec = spec_for(args.dataset, scenario, args.seed)
        workload = (
            build_candor_sift_workload(spec, root=args.root)
            if args.dataset == "candor"
            else build_prepared_workload(spec, root=args.root)
        )
        truth = load_or_compute_truth(
            workload,
            truth_root=(
                args.candor_truth_root
                if args.dataset == "candor"
                else args.truth_root
            ),
            k=10,
            threads=max(16, args.threads * 4),
        )
        backend = DynamicIVF(
            workload.base.shape[1],
            512,
            workload.max_points,
            seed=workload.seed,
            threads=args.threads,
        )
        initial_vectors = np.ascontiguousarray(
            workload.base[workload.initial_rows], dtype=np.float32
        )
        initial_ids = workload.base_ids[workload.initial_rows].astype(np.int64)
        backend.build(initial_vectors, initial_ids)
        for event in workload.events:
            backend.reset_update_stats()
            if len(event.insert_rows):
                backend.insert(
                    np.ascontiguousarray(
                        workload.base[event.insert_rows], dtype=np.float32
                    ),
                    workload.base_ids[event.insert_rows].astype(np.int64),
                )
            if len(event.delete_ids):
                backend.remove(event.delete_ids)
            online_rows = event.online_rows[:300]
            eval_rows = event.eval_rows[:100]
            online_queries = np.ascontiguousarray(
                workload.queries[online_rows], dtype=np.float32
            )
            eval_queries = np.ascontiguousarray(
                workload.queries[eval_rows], dtype=np.float32
            )
            truth_eval = truth[event.window][: len(eval_rows)]
            for probe in args.probes:
                if event.window == 0 or len(online_rows) == 0:
                    online, online_cpu, online_wall = (None, 0.0, 0.0)
                else:
                    online, online_cpu, online_wall = measure(
                        lambda: backend.query_grouped(
                            online_queries, probe, k=10
                        )
                    )
                eval_result, eval_cpu, eval_wall = measure(
                    lambda: backend.query_grouped(eval_queries, probe, k=10)
                )
                recall = recall_at_k(eval_result.ids, truth_eval)
                all_rows.append(
                    {
                        "dataset": args.dataset,
                        "scenario": scenario,
                        "seed": args.seed,
                        "window": event.window,
                        "live_size": backend.live_count,
                        "nlist": int(backend.active.sum()),
                        "nprobe": probe,
                        "recall": recall,
                        "search_cpu_s": online_cpu + eval_cpu,
                        "online_wall_ms": online_wall,
                        "online_qps": (
                            len(online_queries) / max(online_wall / 1000.0, 1e-12)
                            if online is not None
                            else np.nan
                        ),
                    }
                )
    frame = pd.DataFrame(all_rows)
    frame.to_csv(out / "grouped_stream_sweep_windows.csv", index=False)
    summary = (
        frame[frame.window > 0]
        .groupby(["dataset", "scenario", "nprobe"], as_index=False)
        .agg(
            recall_mean=("recall", "mean"),
            recall_min=("recall", "min"),
            search_cpu_s=("search_cpu_s", "sum"),
            qps_mean=("online_qps", "mean"),
        )
        .sort_values(["dataset", "scenario", "nprobe"])
    )
    selected = []
    for (dataset, scenario), group in summary.groupby(["dataset", "scenario"]):
        eligible = group[group.recall_min >= args.target]
        chosen = (
            eligible.sort_values("search_cpu_s").iloc[0]
            if len(eligible)
            else group.sort_values("recall_min", ascending=False).iloc[0]
        )
        selected.append(chosen.to_dict())
    pd.DataFrame(selected).to_csv(out / "grouped_stream_sweep_selected.csv", index=False)
    summary.to_csv(out / "grouped_stream_sweep_summary.csv", index=False)
    print(summary.to_string(index=False))
    print("\nselected")
    print(pd.DataFrame(selected).to_string(index=False))


if __name__ == "__main__":
    main()
