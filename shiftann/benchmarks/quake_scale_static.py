"""Static 10M SIFT pilot for official Quake fixed probing and APS.

Data format: the HuggingFace ``Nanvivi/sift10m-modify`` files
``base.bin``, ``query.bin`` and ``gt_10m.bin``. Each file starts with
two uint32 values (n, d); base/query entries are uint8, ground truth
entries are int32.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import process_time_ns

import numpy as np
import pandas as pd

from shiftann.backend import QuakeBackend, build_or_load_initial
from shiftann.config import IndexConfig
from shiftann.data import recall_at_k


def read_u8_vectors(path: str | Path) -> np.ndarray:
    path = Path(path)
    with path.open("rb") as handle:
        n, d = np.fromfile(handle, dtype=np.uint32, count=2)
    expected = 8 + int(n) * int(d)
    if path.stat().st_size != expected:
        raise ValueError(f"{path}: expected {expected} bytes")
    return np.asarray(
        np.memmap(path, dtype=np.uint8, mode="r", offset=8, shape=(int(n), int(d))),
        dtype=np.float32,
    )


def read_i32_matrix(path: str | Path) -> np.ndarray:
    path = Path(path)
    with path.open("rb") as handle:
        n, d = np.fromfile(handle, dtype=np.uint32, count=2)
    expected = 8 + int(n) * int(d) * 4
    if path.stat().st_size != expected:
        raise ValueError(f"{path}: expected {expected} bytes")
    return np.fromfile(path, dtype=np.int32, offset=8).reshape(int(n), int(d))


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-quake-scale-static")
    parser.add_argument("--root", default="data/raw/sift10m")
    parser.add_argument("--out", default="reports/data/bench-v33-sift10m")
    parser.add_argument("--nlist", type=int, default=512)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--queries", type=int, default=200)
    parser.add_argument("--nprobes", default="32,64,128,256,512")
    parser.add_argument("--targets", default="0.90,0.95,0.99")
    parser.add_argument("--aps-nprobe", type=int, default=8)
    parser.add_argument("--cache-root", default="results/_cache/quake-scale")
    args = parser.parse_args()

    root = Path(args.root)
    base = read_u8_vectors(root / "base.bin")
    queries_all = read_u8_vectors(root / "query.bin")
    truth_all = read_i32_matrix(root / "gt_10m.bin")
    queries = np.ascontiguousarray(queries_all[: args.queries], dtype=np.float32)
    truth = np.ascontiguousarray(truth_all[: args.queries, :10], dtype=np.int64)
    ids = np.arange(len(base), dtype=np.int64)
    config = IndexConfig(
        backend="quake",
        nlist=args.nlist,
        threads=args.threads,
        target_recall=0.99,
        quake_window_size=1200,
        min_partition_size=100,
        max_partition_size=3000,
    )
    backend, build_cpu, build_wall, cache_path = build_or_load_initial(
        base, ids, config, args.cache_root
    )
    print(
        f"built/loaded nlist={backend.nlist()} build_cpu={build_cpu:.2f}s "
        f"path={cache_path}",
        flush=True,
    )
    rows: list[dict] = []
    variants: list[tuple[str, int, float]] = [
        ("fixed", int(probe), -1.0)
        for probe in args.nprobes.split(",")
        if probe
    ]
    variants += [
        (f"aps-{float(target):.2f}", args.aps_nprobe, float(target))
        for target in args.targets.split(",")
        if target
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
                "dataset": "sift10m",
                "nlist": backend.nlist(),
                "method": name,
                "nprobe": nprobe,
                "recall_target": target,
                "queries": len(queries),
                "recall": recall_at_k(result.ids, truth),
                "cpu_s": cpu,
                "mean_ms": float(np.mean(result.wall_ms)),
                "p95_ms": float(np.percentile(result.wall_ms, 95)),
                "partitions_scanned": float(np.mean(result.partitions_scanned)),
                "build_cpu_s": build_cpu,
                "build_wall_ms": build_wall,
            }
        )
        print(
            f"{name} nprobe={nprobe} recall={rows[-1]['recall']:.4f} "
            f"p95={rows[-1]['p95_ms']:.2f}ms parts={rows[-1]['partitions_scanned']:.1f}",
            flush=True,
        )
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    frame.to_csv(out / "scale_static.csv", index=False)
    (out / "manifest.json").write_text(
        json.dumps(
            {
                "nlist": args.nlist,
                "threads": args.threads,
                "queries": args.queries,
                "base": len(base),
            },
            indent=2,
        )
    )
    print(frame.to_string(index=False))


if __name__ == "__main__":
    main()
