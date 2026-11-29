from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import numpy as np
import pandas as pd

from shiftann.data import load_dataset

from .ivf import DynamicIVF


def measure(fn, repeats: int) -> tuple[object, float, float]:
    best_cpu = float("inf")
    best_wall = float("inf")
    best_value = None
    for _ in range(repeats):
        start_cpu = process_time_ns()
        start_wall = perf_counter_ns()
        value = fn()
        cpu = (process_time_ns() - start_cpu) / 1e9
        wall = (perf_counter_ns() - start_wall) / 1e6
        if cpu < best_cpu:
            best_cpu = cpu
            best_wall = wall
            best_value = value
    return best_value, best_cpu, best_wall


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-grouped-scan")
    parser.add_argument("--dataset", choices=["sift", "glove"], required=True)
    parser.add_argument("--root", default="data")
    parser.add_argument("--nprobe", type=int, required=True)
    parser.add_argument("--queries", type=int, default=900)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--out", default="reports/data/bench-v17")
    args = parser.parse_args()
    data = load_dataset(args.dataset, args.root)
    initial_rows = data.initial[:650_000] if args.dataset == "sift" else data.initial[:850_000]
    initial_vectors = np.ascontiguousarray(data.base[initial_rows], dtype=np.float32)
    initial_ids = data.base_ids[initial_rows].astype(np.int64)
    index = DynamicIVF(
        data.dimension,
        512,
        len(data.base),
        seed=45,
        threads=args.threads,
    )
    build_start = process_time_ns()
    index.build(initial_vectors, initial_ids)
    build_cpu = (process_time_ns() - build_start) / 1e9
    query_rows = data.test[: args.queries]
    queries = np.ascontiguousarray(data.queries[query_rows], dtype=np.float32)
    warm = min(32, len(queries))
    index.query(queries[:warm], args.nprobe, k=10)
    index.query_grouped(queries[:warm], args.nprobe, k=10)
    per_query, per_cpu, per_wall = measure(
        lambda: index.query(queries, args.nprobe, k=10),
        args.repeats,
    )
    grouped, grouped_cpu, grouped_wall = measure(
        lambda: index.query_grouped(queries, args.nprobe, k=10),
        args.repeats,
    )
    mismatches = sum(
        set(left.tolist()) != set(right.tolist())
        for left, right in zip(per_query.ids, grouped.ids)
    )
    distance_mismatches = sum(
        not np.allclose(
            np.sort(per_query.distances[row]),
            np.sort(grouped.distances[row]),
            atol=1e-4,
            rtol=1e-5,
        )
        for row in range(len(queries))
    )
    row = {
        "dataset": args.dataset,
        "live_size": len(initial_rows),
        "nlist": int(index.active.sum()),
        "nprobe": args.nprobe,
        "queries": len(queries),
        "threads": args.threads,
        "build_cpu_s": build_cpu,
        "per_query_cpu_s": per_cpu,
        "grouped_cpu_s": grouped_cpu,
        "per_query_wall_ms": per_wall,
        "grouped_wall_ms": grouped_wall,
        "cpu_speedup": per_cpu / max(grouped_cpu, 1e-12),
        "wall_speedup": per_wall / max(grouped_wall, 1e-12),
        "qps_per_query": len(queries) / max(per_wall / 1000.0, 1e-12),
        "qps_grouped": len(queries) / max(grouped_wall / 1000.0, 1e-12),
        "per_query_lists_scanned_mean": float(np.mean(per_query.lists_scanned)),
        "grouped_lists_scanned_mean": grouped.lists_scanned_mean,
        "per_query_candidates_mean": float(np.mean(per_query.candidates)),
        "grouped_candidates_mean": grouped.candidates_mean,
        "result_mismatches": mismatches,
        "distance_mismatches": distance_mismatches,
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "grouped_scan.csv"
    frame = pd.DataFrame([row])
    if path.exists():
        old = pd.read_csv(path)
        keep = ~(
            (old.dataset == row["dataset"])
            & (old.nprobe == row["nprobe"])
            & (old.queries == row["queries"])
            & (old.threads == row["threads"])
        )
        frame = pd.concat([old[keep], frame], ignore_index=True)
    frame.to_csv(path, index=False)
    (out / "grouped_scan.json").write_text(json.dumps(row, indent=2))
    print(json.dumps(row, indent=2))


if __name__ == "__main__":
    main()
