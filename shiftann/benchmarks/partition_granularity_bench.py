"""Sweep IVF partition granularity under a fixed grouped-scan protocol.

Quake's multi-level partition tree gives it finer probe granularity than a flat
IVF with a small nlist.  This benchmark isolates that mechanism: build the same
stream with nlist in {512, 1024, 2048}, keep the index frozen, and measure
Recall@10 and search CPU for several nprobe values at every checkpoint.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import numpy as np
import pandas as pd

from shiftann.data import recall_at_k

from .batch_stream_bench import spec_for
from .ivf import DynamicIVF
from .workloads import (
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


def parse_nprobes(text: str) -> list[int]:
    return sorted({int(item) for item in text.split(",") if item})


DEFAULT_NPROBES = {
    "sift": "24,32,40,48,64,96,128,192,256",
    "glove": "32,48,64,96,128,192,256,384,512",
    "candor": "16,24,32,40,48,64,96,128",
}


def run_profile(
    workload,
    truth,
    *,
    dataset: str,
    scenario: str,
    nlist: int,
    nprobes: list[int],
    threads: int,
) -> list[dict]:
    backend = DynamicIVF(
        workload.base.shape[1],
        nlist,
        workload.max_points,
        seed=workload.seed,
        threads=threads,
    )
    initial_vectors = np.ascontiguousarray(
        workload.base[workload.initial_rows], dtype=np.float32
    )
    initial_ids = workload.base_ids[workload.initial_rows].astype(np.int64)
    build_cpu, _, build_wall = measure(
        lambda: backend.build(initial_vectors, initial_ids)
    )
    rows: list[dict] = []
    for event in workload.events:
        insert_vectors = np.ascontiguousarray(
            workload.base[event.insert_rows], dtype=np.float32
        )
        insert_ids = workload.base_ids[event.insert_rows].astype(np.int64)
        update_start = process_time_ns()
        if len(event.insert_rows):
            backend.insert(insert_vectors, insert_ids)
        if len(event.delete_ids):
            backend.remove(event.delete_ids)
        update_cpu = (process_time_ns() - update_start) / 1e9
        online_rows = event.online_rows[:300]
        eval_rows = event.eval_rows[:100]
        online_queries = np.ascontiguousarray(
            workload.queries[online_rows], dtype=np.float32
        )
        eval_queries = np.ascontiguousarray(
            workload.queries[eval_rows], dtype=np.float32
        )
        truth_eval = truth[event.window][: len(eval_rows)]
        active = int(backend.active.sum())
        for requested in nprobes:
            nprobe = min(requested, active)
            online_result, online_cpu, online_wall = measure(
                lambda: backend.query_grouped(online_queries, nprobe, k=10)
            )
            eval_result, eval_cpu, _ = measure(
                lambda: backend.query_grouped(eval_queries, nprobe, k=10)
            )
            rows.append(
                {
                    "dataset": dataset,
                    "scenario": scenario,
                    "seed": workload.seed,
                    "nlist": nlist,
                    "nprobe": requested,
                    "scan_impl": "vectorized_merge",
                    "window": event.window,
                    "live_size": backend.live_count,
                    "active_lists": active,
                    "probe_fraction": requested / max(active, 1),
                    "updates": len(event.insert_rows) + len(event.delete_ids),
                    "update_cpu_s": update_cpu,
                    "search_cpu_s": online_cpu + eval_cpu,
                    "online_cpu_s": online_cpu,
                    "eval_cpu_s": eval_cpu,
                    "online_batch_wall_ms": online_wall,
                    "online_qps": len(online_queries)
                    / max(online_wall / 1000.0, 1e-12),
                    "online_candidates_mean": online_result.candidates_mean,
                    "online_lists_scanned_mean": online_result.lists_scanned_mean,
                    "eval_recall": recall_at_k(eval_result.ids, truth_eval),
                    "build_cpu_s": build_cpu,
                    "build_wall_ms": build_wall,
                }
            )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-partition-granularity")
    parser.add_argument("--root", default="data")
    parser.add_argument("--truth-root", default="results/bench-v12/heldout/_truth")
    parser.add_argument("--out", default="reports/data/bench-v27")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--datasets", nargs="+", default=["sift", "glove"])
    parser.add_argument("--scenarios", nargs="+", default=["S3", "S5"])
    parser.add_argument("--seeds", nargs="+", type=int, default=[48])
    parser.add_argument("--candor-seeds", nargs="+", type=int, default=[48])
    parser.add_argument("--candor-truth-root", default="results/bench-v9/candor/_truth")
    parser.add_argument("--nlists", nargs="+", type=int, default=[512, 1024, 2048])
    parser.add_argument("--nprobes", default=None)
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tasks = []
    for dataset in args.datasets:
        if dataset == "candor":
            for seed in args.candor_seeds:
                tasks.append(("candor", "CANDOR", seed, args.candor_truth_root))
        else:
            for scenario in args.scenarios:
                for seed in args.seeds:
                    tasks.append((dataset, scenario, seed, args.truth_root))

    all_rows: list[dict] = []
    for dataset, scenario, seed, truth_root in tasks:
        spec = spec_for(dataset, scenario, seed)
        print(f"building {dataset}/{scenario}/seed={seed}", flush=True)
        workload = (
            build_candor_sift_workload(spec, root=args.root)
            if dataset == "candor"
            else build_prepared_workload(spec, root=args.root)
        )
        truth = load_or_compute_truth(
            workload,
            truth_root=truth_root,
            k=10,
            threads=max(16, args.threads * 4),
        )
        nprobes = (
            parse_nprobes(args.nprobes)
            if args.nprobes
            else parse_nprobes(DEFAULT_NPROBES[dataset])
        )
        for nlist in args.nlists:
            print(f"  nlist={nlist} nprobes={nprobes}", flush=True)
            all_rows.extend(
                run_profile(
                    workload,
                    truth,
                    dataset=dataset,
                    scenario=scenario,
                    nlist=nlist,
                    nprobes=nprobes,
                    threads=args.threads,
                )
            )

    frame = pd.DataFrame(all_rows)
    frame.to_csv(out / "partition_granularity_windows.csv", index=False)
    summary = (
        frame[frame.window > 0]
        .groupby(["dataset", "scenario", "nlist", "nprobe"], as_index=False)
        .agg(
            recall_mean=("eval_recall", "mean"),
            recall_min=("eval_recall", "min"),
            search_cpu_s=("search_cpu_s", "sum"),
            qps_mean=("online_qps", "mean"),
            candidates_mean=("online_candidates_mean", "mean"),
            probe_fraction=("probe_fraction", "mean"),
            build_cpu_s=("build_cpu_s", "first"),
        )
        .sort_values(["dataset", "scenario", "nlist", "nprobe"])
    )
    summary.to_csv(out / "partition_granularity_summary.csv", index=False)
    (out / "manifest.json").write_text(
        json.dumps(
            {
                "records": len(frame),
                "nlists": args.nlists,
                "nprobes": nprobes,
                "threads": args.threads,
            },
            indent=2,
        )
    )
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
