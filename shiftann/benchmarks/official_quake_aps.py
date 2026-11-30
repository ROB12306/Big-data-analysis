"""Pilot the official Quake backend with fixed nprobe and APS targets.

This is a controlled check of the mechanism claim in ``docs/WHY_QUAKE_WINS.md``:
run the compiled Quake index on the same SIFT stream, with the same exact truth,
and compare fixed probing against Adaptive Partition Scanning at 90% and 99%
targets. The index is frozen: no maintenance call is made.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import numpy as np
import pandas as pd

from shiftann.backend import QuakeBackend, build_or_load_initial
from shiftann.config import IndexConfig
from shiftann.data import recall_at_k

from .batch_stream_bench import spec_for
from .workloads import (
    build_candor_sift_workload,
    build_prepared_workload,
    load_or_compute_truth,
)


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-official-quake-aps")
    parser.add_argument("--root", default="data")
    parser.add_argument("--truth-root", default="results/bench-v12/heldout/_truth")
    parser.add_argument("--out", default="reports/data/bench-v31")
    parser.add_argument("--dataset", default="sift")
    parser.add_argument("--scenario", default="S3")
    parser.add_argument("--seed", type=int, default=48)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--nlist", type=int, default=512)
    parser.add_argument("--queries", type=int, default=100)
    parser.add_argument("--nprobes", default="8,10,12,16,24,32,48,64")
    parser.add_argument("--targets", default="0.90,0.95,0.99")
    parser.add_argument("--aps-nprobe", type=int, default=8)
    parser.add_argument("--maintenance", action="store_true")
    parser.add_argument("--cache-root", default="results/_cache/official-quake")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    spec = spec_for(args.dataset, args.scenario, args.seed)
    workload = (
        build_candor_sift_workload(spec, root=args.root)
        if args.dataset == "candor"
        else build_prepared_workload(spec, root=args.root)
    )
    truth = load_or_compute_truth(
        workload,
        truth_root=args.truth_root,
        k=10,
        threads=max(16, args.threads * 4),
    )
    config = IndexConfig(
        backend="quake",
        nlist=args.nlist,
        nprobes=[int(x) for x in args.nprobes.split(",") if x],
        target_recall=0.99,
        threads=args.threads,
        quake_window_size=1200,
        min_partition_size=100,
        max_partition_size=3000,
    )
    initial_vectors = np.ascontiguousarray(
        workload.base[workload.initial_rows], dtype=np.float32
    )
    initial_ids = workload.base_ids[workload.initial_rows].astype(np.int64)
    backend, build_cpu, build_wall, cache_path = build_or_load_initial(
        initial_vectors, initial_ids, config, args.cache_root
    )
    print(
        f"built/loaded official Quake: nlist={backend.nlist()} "
        f"build_cpu={build_cpu:.2f}s path={cache_path}",
        flush=True,
    )
    fixed_probes = [int(x) for x in args.nprobes.split(",") if x]
    targets = [float(x) for x in args.targets.split(",") if x]
    rows: list[dict] = []
    for event in workload.events:
        if len(event.insert_rows):
            backend.add(
                np.ascontiguousarray(
                    workload.base[event.insert_rows], dtype=np.float32
                ),
                workload.base_ids[event.insert_rows].astype(np.int64),
            )
        if len(event.delete_ids):
            backend.remove(event.delete_ids.astype(np.int64))
        maintenance_cpu = 0.0
        maintenance_calls = 0
        n_splits = 0
        n_deletes = 0
        if args.maintenance and event.window > 0:
            start = process_time_ns()
            info = backend.maintenance()
            maintenance_cpu = (process_time_ns() - start) / 1e9
            maintenance_calls = 1
            n_splits = int(info.n_splits)
            n_deletes = int(info.n_deletes)
        query_rows = event.eval_rows[: args.queries]
        if event.window == 0 or len(query_rows) == 0:
            continue
        queries = np.ascontiguousarray(
            workload.queries[query_rows], dtype=np.float32
        )
        truth_eval = truth[event.window][: len(query_rows)]
        variants: list[tuple[str, int, float]] = [
            ("fixed", probe, -1.0) for probe in fixed_probes
        ]
        variants += [
            (f"aps-{target:.2f}", args.aps_nprobe, target)
            for target in targets
        ]
        for name, nprobe, target in variants:
            start = process_time_ns()
            result = backend.search(
                queries,
                nprobe,
                track_hits=False,
                warmup=1,
                recall_target=target,
            )
            cpu = (process_time_ns() - start) / 1e9
            rows.append(
                {
                    "dataset": args.dataset,
                    "scenario": args.scenario,
                    "seed": args.seed,
                    "window": event.window,
                    "live_size": backend.ntotal(),
                    "nlist": backend.nlist(),
                    "method": name,
                    "nprobe": nprobe,
                    "recall_target": target,
                    "recall": recall_at_k(result.ids, truth_eval),
                    "cpu_s": cpu,
                    "mean_ms": float(np.mean(result.wall_ms)),
                    "p95_ms": float(np.percentile(result.wall_ms, 95)),
                    "partitions_scanned": float(
                        np.mean(result.partitions_scanned)
                    ),
                    "queries": len(query_rows),
                    "maintenance": bool(args.maintenance),
                    "maintenance_cpu_s": maintenance_cpu,
                    "maintenance_calls": maintenance_calls,
                    "n_splits": n_splits,
                    "n_deletes": n_deletes,
                    "build_cpu_s": build_cpu,
                    "build_wall_ms": build_wall,
                }
            )
        print(
            f"window {event.window}: live={backend.ntotal()} "
            f"nlist={backend.nlist()}",
            flush=True,
        )
    frame = pd.DataFrame(rows)
    frame.to_csv(out / "official_quake_windows.csv", index=False)
    summary = (
        frame.groupby(["dataset", "scenario", "method", "nprobe"], as_index=False)
        .agg(
            recall_mean=("recall", "mean"),
            recall_min=("recall", "min"),
            cpu_s=("cpu_s", "sum"),
            mean_ms=("mean_ms", "mean"),
            p95_ms=("p95_ms", "median"),
            partitions_scanned=("partitions_scanned", "mean"),
        )
        .sort_values(["method", "nprobe"])
    )
    summary.to_csv(out / "official_quake_summary.csv", index=False)
    (out / "manifest.json").write_text(
        json.dumps(
            {
                "records": len(frame),
                "threads": args.threads,
                "nlist": args.nlist,
                "queries": args.queries,
                "nprobes": fixed_probes,
                "targets": targets,
                "aps_nprobe": args.aps_nprobe,
            },
            indent=2,
        )
    )
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
