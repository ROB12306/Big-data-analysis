from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import numpy as np
import pandas as pd

from shiftann.data import recall_at_k

from .ivf import DynamicIVF
from .methods import build_methods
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


def spec_for(dataset: str, scenario: str, seed: int = 48) -> BenchmarkSpec:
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


def base_probe(dataset: str) -> int:
    return {"sift": 10, "glove": 48, "candor": 16}[dataset]


def high_probe(dataset: str) -> int:
    return {"sift": 48, "glove": 128, "candor": 48}[dataset]


def low_probe(dataset: str) -> int:
    return {"sift": 32, "glove": 128, "candor": 40}[dataset]


def target_probe(dataset: str) -> int:
    """Worst-window 0.99 probe width at the robust nlist."""
    return {"sift": 80, "glove": 384, "candor": 80}[dataset]


def target_probe512(dataset: str) -> int:
    """Robust worst-window 0.99 probe width at nlist 512."""
    return {"sift": 64, "glove": 384, "candor": 64}[dataset]


def target_nlist(dataset: str) -> int:
    return {"sift": 1024, "glove": 512, "candor": 1024}[dataset]


def run_one(
    workload,
    truth,
    *,
    dataset: str,
    scenario: str,
    method_name: str,
    query_mode: str,
    nprobe: int,
    maintenance: str,
    threads: int,
    nlist: int = 512,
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
    method = build_methods(
        [maintenance],
        clock_period=2,
        max_partition_size=5000 if dataset == "glove" else 3000,
        min_partition_size=40 if dataset == "candor" else (80 if dataset == "sift" else 160),
        shift_budget_fraction=0.15,
    )[maintenance]
    method.reset()
    rows = []
    updates_since = 0
    last_control_probe = None
    last_control_nlist = None
    reference_p95 = None
    last_p95 = None
    for event in workload.events:
        backend.reset_update_stats()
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
        updates = len(event.insert_rows) + len(event.delete_ids)
        state, state_cpu = backend.state(update_count=updates)
        decision = method.decide(
            backend,
            state,
            window=event.window,
            updates=updates,
            updates_since=updates_since,
            last_p95_ms=last_p95,
            reference_p95_ms=reference_p95 or 0.0,
            budget_s=getattr(method, "budget_s", 0.0),
            initial_live_size=len(workload.initial_rows),
        )
        maintenance_cpu = 0.0
        maintenance_action = "none"
        maintenance_calls = 0
        if decision.maintain:
            result, maintenance_cpu, _ = measure(
                lambda: method.maintain(backend, state)
            )
            maintenance_action = result.action
            maintenance_calls = 1
            updates_since = 0
        else:
            updates_since += updates

        online_rows = event.online_rows[:300]
        eval_rows = event.eval_rows[:100]
        online_queries = np.ascontiguousarray(
            workload.queries[online_rows], dtype=np.float32
        )
        eval_queries = np.ascontiguousarray(
            workload.queries[eval_rows], dtype=np.float32
        )
        if event.window == 0 or len(online_rows) == 0:
            online_result = None
            online_cpu = online_wall = 0.0
            online_p95 = 0.0
            online_lists = 0.0
            online_candidates = 0.0
        elif query_mode == "per_query":
            online_result, online_cpu, online_wall = measure(
                lambda: backend.query(online_queries, nprobe, k=10)
            )
            online_p95 = float(np.percentile(online_result.latency_ms, 95))
            online_lists = float(np.mean(online_result.lists_scanned))
            online_candidates = float(np.mean(online_result.candidates))
        else:
            online_result, online_cpu, online_wall = measure(
                lambda: backend.query_grouped(online_queries, nprobe, k=10)
            )
            online_p95 = float("nan")
            online_lists = float(online_result.lists_scanned_mean)
            online_candidates = float(online_result.candidates_mean)
        if query_mode == "per_query":
            eval_result, eval_cpu, eval_wall = measure(
                lambda: backend.query(eval_queries, nprobe, k=10)
            )
        else:
            eval_result, eval_cpu, eval_wall = measure(
                lambda: backend.query_grouped(eval_queries, nprobe, k=10)
            )
        truth_eval = truth[event.window][: len(eval_rows)]
        recall = recall_at_k(eval_result.ids, truth_eval)
        if reference_p95 is None:
            reference_p95 = online_p95 if np.isfinite(online_p95) else online_wall / max(1, len(online_queries))
        if np.isfinite(online_p95):
            last_p95 = online_p95
        if hasattr(method, "accrue"):
            method.accrue(online_cpu)
        rows.append(
            {
                "dataset": dataset,
                "scenario": scenario,
                "seed": workload.seed,
                "method": method_name,
                "query_mode": query_mode,
                "nprobe": nprobe,
                "window": event.window,
                "live_size": backend.live_count,
                "nlist": int(backend.active.sum()),
                "updates": updates,
                "maintenance_calls": maintenance_calls,
                "maintenance_action": maintenance_action,
                "update_cpu_s": update_cpu,
                "maintenance_cpu_s": maintenance_cpu,
                "state_cpu_s": state_cpu,
                "online_cpu_s": online_cpu,
                "eval_cpu_s": eval_cpu,
                "search_cpu_s": online_cpu + eval_cpu,
                "total_cpu_s": update_cpu + maintenance_cpu + online_cpu + eval_cpu,
                "online_batch_wall_ms": online_wall,
                "online_qps": len(online_queries) / max(online_wall / 1000.0, 1e-12),
                "online_p95_ms": online_p95,
                "online_p95_is_batch_na": not np.isfinite(online_p95),
                "online_lists_scanned_mean": online_lists,
                "online_candidates_mean": online_candidates,
                "eval_recall": recall,
                "build_cpu_s": build_cpu,
                "build_wall_ms": build_wall,
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-batch-stream")
    parser.add_argument("--root", default="data")
    parser.add_argument("--truth-root", default="results/bench-v12/heldout/_truth")
    parser.add_argument("--out", default="reports/data/bench-v19")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--datasets", nargs="+", default=["sift", "glove"])
    parser.add_argument("--scenarios", nargs="+", default=["S3", "S5"])
    parser.add_argument("--seeds", nargs="+", type=int, default=[48])
    parser.add_argument("--candor-seeds", nargs="+", type=int, default=[45])
    parser.add_argument("--candor-truth-root", default="results/bench-v9/candor/_truth")
    parser.add_argument(
        "--variants",
        nargs="+",
        default=["PQ-base", "GQ-base", "GQ-high", "GQ-high-Router"],
    )
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    all_rows = []
    tasks = []
    for dataset in args.datasets:
        if dataset == "candor":
            for seed in args.candor_seeds:
                tasks.append(("candor", "CANDOR", seed, args.candor_truth_root))
        else:
            for scenario in args.scenarios:
                for seed in args.seeds:
                    tasks.append((dataset, scenario, seed, args.truth_root))
    for dataset, scenario, seed, truth_root in tasks:
        spec = spec_for(dataset, scenario, seed)
        print(f"building {dataset}/{scenario}/seed={seed}")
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
        variants = [
            ("PQ-base", "per_query", base_probe(dataset), "Frozen", 512),
            ("GQ-base", "grouped", base_probe(dataset), "Frozen", 512),
            ("GQ-high", "grouped", high_probe(dataset), "Frozen", 512),
            ("GQ-high-Router", "grouped", high_probe(dataset), "SHIFT-Router", 512),
            ("GQ-low", "grouped", low_probe(dataset), "Frozen", 512),
            ("GQ-low-Router", "grouped", low_probe(dataset), "SHIFT-Router", 512),
            ("GQ-target512", "grouped", target_probe512(dataset), "Frozen", 512),
            ("GQ-target", "grouped", target_probe(dataset), "Frozen", target_nlist(dataset)),
            (
                "GQ-target-Router",
                "grouped",
                target_probe(dataset),
                "SHIFT-Router",
                target_nlist(dataset),
            ),
        ]
        variants = [item for item in variants if item[0] in args.variants]
        for method_name, mode, nprobe, maintenance, nlist in variants:
            print(f"  {method_name}")
            all_rows.extend(
                run_one(
                    workload,
                    truth,
                    dataset=dataset,
                    scenario=scenario,
                    method_name=method_name,
                    query_mode=mode,
                    nprobe=nprobe,
                    maintenance=maintenance,
                    threads=args.threads,
                    nlist=nlist,
                )
            )
    frame = pd.DataFrame(all_rows)
    frame.to_csv(out / "batch_stream_windows.csv", index=False)
    summary = (
        frame[frame.window > 0]
        .groupby(["dataset", "scenario", "method"], as_index=False)
        .agg(
            recall_mean=("eval_recall", "mean"),
            recall_min=("eval_recall", "min"),
            total_cpu_s=("total_cpu_s", "sum"),
            search_cpu_s=("search_cpu_s", "sum"),
            maintenance_cpu_s=("maintenance_cpu_s", "sum"),
            qps_mean=("online_qps", "mean"),
            p95_median=("online_p95_ms", "median"),
            maintenance_calls=("maintenance_calls", "sum"),
        )
        .sort_values(["dataset", "scenario", "method"])
    )
    summary.to_csv(out / "batch_stream_summary.csv", index=False)
    (out / "manifest.json").write_text(
        json.dumps({"records": len(frame), "variants": frame.method.unique().tolist()}, indent=2)
    )
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
