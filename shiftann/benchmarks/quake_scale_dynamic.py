"""10M dynamic growth pilot for official Quake maintenance vs frozen.

Initial set: first 9M SIFT10M vectors. Inserts: the remaining 1M vectors,
ordered by distance to a hotspot query so writes are spatially concentrated.
Ten windows of 100k inserts. Exact live-set truth is computed with
faiss.IndexFlatL2 at each checkpoint. Two independent Quake indexes are used:
one frozen, one maintained.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import process_time_ns

import faiss
import numpy as np
import pandas as pd

from shiftann.backend import QuakeBackend, build_or_load_initial
from shiftann.config import IndexConfig
from shiftann.data import recall_at_k

from .quake_scale_static import read_u8_vectors


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-quake-scale-dynamic")
    parser.add_argument("--root", default="data/raw/sift10m")
    parser.add_argument("--out", default="reports/data/bench-v34-sift10m-dynamic")
    parser.add_argument("--initial", type=int, default=9_000_000)
    parser.add_argument("--windows", type=int, default=10)
    parser.add_argument("--inserts-per-window", type=int, default=100_000)
    parser.add_argument("--queries-per-window", type=int, default=200)
    parser.add_argument("--nlist", type=int, default=2048)
    parser.add_argument("--min-partition-size", type=int, default=100)
    parser.add_argument("--max-partition-size", type=int, default=30_000)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--nprobes", default="32,64,128")
    parser.add_argument("--targets", default="0.90,0.95,0.99")
    parser.add_argument("--aps-nprobe", type=int, default=8)
    parser.add_argument("--cache-root", default="results/_cache/quake-scale")
    args = parser.parse_args()

    root = Path(args.root)
    base = read_u8_vectors(root / "base.bin")
    queries_all = read_u8_vectors(root / "query.bin")
    initial = np.ascontiguousarray(base[: args.initial], dtype=np.float32)
    candidates = base[args.initial :].copy()
    ids = np.arange(len(initial), dtype=np.int64)
    config = IndexConfig(
        backend="quake",
        nlist=args.nlist,
        threads=args.threads,
        target_recall=0.99,
        quake_window_size=max(1200, args.inserts_per_window),
        min_partition_size=args.min_partition_size,
        max_partition_size=args.max_partition_size,
    )
    frozen, build_cpu, build_wall, cache_path = build_or_load_initial(
        initial, ids, config, args.cache_root
    )
    maintained, _, _, _ = build_or_load_initial(
        initial, ids, config, args.cache_root
    )
    print(
        f"built/loaded nlist={frozen.nlist()} build_cpu={build_cpu:.2f}s "
        f"path={cache_path}",
        flush=True,
    )

    hotspot = np.ascontiguousarray(
        queries_all[: max(1, args.queries_per_window)].mean(axis=0),
        dtype=np.float32,
    )
    candidate_dist = np.einsum(
        "ij,ij->i", candidates - hotspot, candidates - hotspot
    )
    order = np.argsort(candidate_dist)
    candidates = candidates[order]
    next_id = len(initial)
    live_vectors = initial.copy()
    live_ids = ids.copy()
    flat = faiss.IndexFlatL2(initial.shape[1])
    faiss.omp_set_num_threads(max(8, args.threads * 4))
    flat.add(live_vectors)

    fixed_probes = [int(x) for x in args.nprobes.split(",") if x]
    targets = [float(x) for x in args.targets.split(",") if x]
    variants: list[tuple[str, int, float]] = [
        ("fixed", probe, -1.0) for probe in fixed_probes
    ] + [
        (f"aps-{target:.2f}", args.aps_nprobe, target) for target in targets
    ]
    rows: list[dict] = []
    for window in range(args.windows):
        start = window * args.inserts_per_window
        stop = min(start + args.inserts_per_window, len(candidates))
        batch = np.ascontiguousarray(candidates[start:stop], dtype=np.float32)
        batch_ids = np.arange(next_id, next_id + len(batch), dtype=np.int64)
        next_id += len(batch)
        frozen.add(batch, batch_ids)
        maintained.add(batch, batch_ids)
        maintenance_cpu = 0.0
        maintenance_calls = 0
        n_splits = 0
        n_deletes = 0
        if window > 0:
            t0 = process_time_ns()
            info = maintained.maintenance()
            maintenance_cpu = (process_time_ns() - t0) / 1e9
            maintenance_calls = 1
            n_splits = int(info.n_splits)
            n_deletes = int(info.n_deletes)
        live_vectors = np.vstack([live_vectors, batch])
        live_ids = np.concatenate([live_ids, batch_ids])
        flat.add(batch)
        qstart = (window * args.queries_per_window) % len(queries_all)
        queries = np.ascontiguousarray(
            queries_all[qstart : qstart + args.queries_per_window],
            dtype=np.float32,
        )
        _, truth_labels = flat.search(queries, 10)
        truth = live_ids[truth_labels]
        for mode, backend in (("frozen", frozen), ("maintained", maintained)):
            for name, nprobe, target in variants:
                t0 = process_time_ns()
                result = backend.search(
                    queries,
                    nprobe,
                    track_hits=False,
                    warmup=1,
                    recall_target=target,
                )
                cpu = (process_time_ns() - t0) / 1e9
                rows.append(
                    {
                        "window": window,
                        "mode": mode,
                        "method": name,
                        "nprobe": nprobe,
                        "recall_target": target,
                        "live_size": len(live_vectors),
                        "nlist": backend.nlist(),
                        "recall": recall_at_k(result.ids, truth),
                        "cpu_s": cpu,
                        "maintenance_cpu_s": maintenance_cpu
                        if mode == "maintained"
                        else 0.0,
                        "maintenance_calls": maintenance_calls
                        if mode == "maintained"
                        else 0,
                        "n_splits": n_splits if mode == "maintained" else 0,
                        "n_deletes": n_deletes if mode == "maintained" else 0,
                        "p95_ms": float(np.percentile(result.wall_ms, 95)),
                        "partitions_scanned": float(
                            np.mean(result.partitions_scanned)
                        ),
                    }
                )
        print(
            f"window {window}: live={len(live_vectors)} "
            f"nlist frozen={frozen.nlist()} maintained={maintained.nlist()} "
            f"maint_cpu={maintenance_cpu:.2f}s",
            flush=True,
        )
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    frame.to_csv(out / "scale_dynamic_windows.csv", index=False)
    summary = (
        frame.groupby(["mode", "method", "nprobe"], as_index=False)
        .agg(
            recall_mean=("recall", "mean"),
            recall_min=("recall", "min"),
            cpu_s=("cpu_s", "sum"),
            maintenance_cpu_s=("maintenance_cpu_s", "sum"),
            maintenance_calls=("maintenance_calls", "sum"),
            n_splits=("n_splits", "sum"),
            n_deletes=("n_deletes", "sum"),
            p95_ms=("p95_ms", "median"),
            partitions=("partitions_scanned", "mean"),
        )
        .sort_values(["mode", "method", "nprobe"])
    )
    summary.to_csv(out / "scale_dynamic_summary.csv", index=False)
    (out / "manifest.json").write_text(
        json.dumps(
            {
                "initial": args.initial,
                "windows": args.windows,
                "inserts_per_window": args.inserts_per_window,
                "queries_per_window": args.queries_per_window,
                "nlist": args.nlist,
                "threads": args.threads,
            },
            indent=2,
        )
    )
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
