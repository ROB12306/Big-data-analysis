from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import faiss
import numpy as np
import pandas as pd

from shiftann.data import load_dataset, recall_at_k

from .ivf import DynamicIVF


def measure(fn):
    start_cpu = process_time_ns()
    start_wall = perf_counter_ns()
    value = fn()
    return (
        value,
        (process_time_ns() - start_cpu) / 1e9,
        (perf_counter_ns() - start_wall) / 1e6,
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-grouped-frontier")
    parser.add_argument("--dataset", choices=["sift", "glove"], required=True)
    parser.add_argument("--root", default="data")
    parser.add_argument("--probes", nargs="+", type=int, required=True)
    parser.add_argument("--queries", type=int, default=300)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--out", default="reports/data/bench-v18")
    args = parser.parse_args()

    data = load_dataset(args.dataset, args.root)
    initial_rows = (
        data.initial[:650_000] if args.dataset == "sift" else data.initial[:850_000]
    )
    initial_vectors = np.ascontiguousarray(data.base[initial_rows], dtype=np.float32)
    initial_ids = data.base_ids[initial_rows].astype(np.int64)
    index = DynamicIVF(
        data.dimension,
        512,
        len(data.base),
        seed=45,
        threads=args.threads,
    )
    index.build(initial_vectors, initial_ids)
    query_rows = data.test[: args.queries]
    queries = np.ascontiguousarray(data.queries[query_rows], dtype=np.float32)

    faiss.omp_set_num_threads(max(1, args.threads))
    exact = faiss.IndexFlatL2(data.dimension)
    exact.add(initial_vectors)
    _, labels = exact.search(queries, 10)
    truth = initial_ids[labels]

    rows = []
    for nprobe in args.probes:
        index.query(queries[:8], nprobe, k=10)
        index.query_grouped(queries[:8], nprobe, k=10)
        best_per = None
        best_group = None
        for _ in range(args.repeats):
            per, per_cpu, per_wall = measure(
                lambda: index.query(queries, nprobe, k=10)
            )
            grouped, grouped_cpu, grouped_wall = measure(
                lambda: index.query_grouped(queries, nprobe, k=10)
            )
            if best_per is None or per_cpu < best_per[1]:
                best_per = (per, per_cpu, per_wall)
            if best_group is None or grouped_cpu < best_group[1]:
                best_group = (grouped, grouped_cpu, grouped_wall)
        per, per_cpu, per_wall = best_per
        grouped, grouped_cpu, grouped_wall = best_group
        rows.append(
            {
                "dataset": args.dataset,
                "live_size": len(initial_rows),
                "nlist": int(index.active.sum()),
                "nprobe": nprobe,
                "queries": len(queries),
                "threads": args.threads,
                "per_query_cpu_s": per_cpu,
                "grouped_cpu_s": grouped_cpu,
                "per_query_wall_ms": per_wall,
                "grouped_wall_ms": grouped_wall,
                "per_query_recall": recall_at_k(per.ids, truth),
                "grouped_recall": recall_at_k(grouped.ids, truth),
                "per_query_qps": len(queries) / max(per_wall / 1000.0, 1e-12),
                "grouped_qps": len(queries) / max(grouped_wall / 1000.0, 1e-12),
                "distance_mismatches": sum(
                    not np.allclose(
                        np.sort(per.distances[row]),
                        np.sort(grouped.distances[row]),
                        atol=1e-4,
                        rtol=1e-5,
                    )
                    for row in range(len(queries))
                ),
            }
        )
        print(rows[-1])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"grouped_frontier_{args.dataset}.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    print(path)


if __name__ == "__main__":
    main()
