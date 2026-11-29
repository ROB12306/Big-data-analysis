from __future__ import annotations

import os

# Keep BLAS/OpenMP from oversubscribing when several method workers run in
# parallel. The explicit faiss thread count is set again inside each method.
os.environ.setdefault("OMP_NUM_THREADS", "4")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "4")
os.environ.setdefault("MKL_NUM_THREADS", "4")

import argparse
import json
import multiprocessing as mp
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import numpy as np
import pandas as pd
import yaml
import faiss

from shiftann.data import recall_at_k

from .ivf import DynamicIVF
from .methods import MaintenanceMethod, build_methods
from .workloads import (
    BenchmarkSpec,
    Workload,
    build_candor_sift_workload,
    build_prepared_workload,
    calibration_queries,
    load_or_compute_truth,
    write_workload_manifest,
)


@dataclass
class BenchConfig:
    out_dir: str = "results/bench-v2"
    root: str = "data"
    threads: int = 4
    workers: int = 4
    k: int = 10
    clock_period: int = 2
    min_partition_size: int = 120
    max_partition_size: int = 3_000
    shift_budget_fraction: float = 0.20
    methods: list[str] = field(
        default_factory=lambda: [
            "Frozen",
            "PeriodicLocal",
            "PeriodicFull",
            "DeDrift",
            "SPFresh-LIRE",
            "Ada-IVF",
            "Quake-Cost",
            "SHIFT",
            "SHIFT-Budget",
        ]
    )
    specs: list[BenchmarkSpec] = field(default_factory=list)

    @classmethod
    def load(cls, path: str | Path) -> "BenchConfig":
        raw = yaml.safe_load(Path(path).read_text())
        specs = []
        for item in raw.pop("benchmarks", []):
            specs.append(
                BenchmarkSpec(
                    name=item["name"],
                    dataset=item.get("dataset", "sift"),
                    scenario=item.get("scenario", "S3"),
                    seed=int(item.get("seed", 45)),
                    windows=int(item.get("windows", 12)),
                    initial_size=int(item.get("initial_size", 650_000)),
                    inserts_per_window=int(item.get("inserts_per_window", 10_000)),
                    online_per_window=int(item.get("online_per_window", 600)),
                    eval_queries=int(item.get("eval_queries", 300)),
                    hotspot_fraction=float(item.get("hotspot_fraction", 0.95)),
                    drift_start=int(item.get("drift_start", 6)),
                    eval_pool=item.get("eval_pool", "test"),
                    nlist=int(item.get("nlist", 512)),
                    nprobes=tuple(item.get("nprobes", [8, 10, 12, 16, 24, 32, 48, 64])),
                    target_recall=float(item.get("target_recall", 0.90)),
                    calibration_queries=int(item.get("calibration_queries", 300)),
                    candor_initial=int(item.get("candor_initial", 50_000)),
                    candor_step=int(item.get("candor_step", 50_000)),
                )
            )
        return cls(specs=specs, **raw)

    def to_dict(self):
        data = asdict(self)
        return data


@dataclass
class WindowRecord:
    benchmark: str
    dataset: str
    scenario: str
    workload_seed: int
    workload_hash: str
    method: str
    window: int
    build_cpu_s: float
    build_wall_ms: float
    live_size: int
    nlist: int
    nprobe: int
    updates: int
    maintenance_called: bool
    maintenance_reason: str
    maintenance_action: str
    global_rebuild: bool
    lists_modified: int
    vectors_moved: int
    clusters_created: int
    clusters_removed: int
    risk: float
    size_cv: float
    size_max_ratio: float
    residual_ratio: float
    centroid_drift_p95: float
    query_shift: float
    access_hhi: float
    update_topk_share: float
    update_hhi: float
    update_cpu_s: float
    monitor_cpu_s: float
    diagnostic_cpu_s: float
    maintenance_cpu_s: float
    online_cpu_s: float
    eval_cpu_s: float
    maintenance_budget_s: float
    adaptive_prune: bool
    control_recall: float
    control_probe_evals: int
    update_wall_ms: float
    maintenance_wall_ms: float
    online_mean_ms: float
    online_p95_ms: float
    eval_mean_ms: float
    eval_p95_ms: float
    recall: float
    lists_scanned_mean: float
    candidates_mean: float
    slo_violation: bool


_WORKLOADS: dict[str, Workload] = {}
_TRUTH: dict[str, dict[int, np.ndarray]] = {}
_CONFIG: BenchConfig | None = None


def _measure(fn):
    start_wall = perf_counter_ns()
    start_cpu = process_time_ns()
    value = fn()
    cpu = (process_time_ns() - start_cpu) / 1e9
    wall_ms = (perf_counter_ns() - start_wall) / 1e6
    return value, cpu, wall_ms


def _control_probe_for_recall(
    backend: DynamicIVF,
    monitor_queries: np.ndarray,
    *,
    start_probe: int,
    max_probe: int,
    target_recall: float,
    k: int,
    threads: int,
) -> tuple[int, float, float, int]:
    """Choose nprobe from exact recall on a disjoint monitoring sample.

    The exact ground truth is built over the current live set. This is charged
    to monitoring CPU and never touches the held-out evaluation queries.
    """
    start_wall = perf_counter_ns()
    start_cpu = process_time_ns()
    live_positions = np.flatnonzero(backend.alive)
    live_vectors = np.ascontiguousarray(backend.vectors[live_positions], dtype=np.float32)
    live_ids = backend.ids[live_positions]
    faiss.omp_set_num_threads(max(1, threads))
    exact = faiss.IndexFlatL2(backend.dim)
    exact.add(live_vectors)
    _, labels = exact.search(
        np.ascontiguousarray(monitor_queries, dtype=np.float32),
        int(k),
    )
    truth = live_ids[labels]

    saved_hits = backend.query_hits_window.copy()
    saved_prev = backend.query_hits_prev.copy()
    saved_temperature = backend.query_temperature.copy()
    evaluations = 0
    step = max(1, int(round(start_probe * 0.10)))

    def evaluate(probe: int) -> float:
        nonlocal evaluations
        result = backend.query(monitor_queries, probe, k=k)
        evaluations += 1
        return recall_at_k(result.ids, truth)

    current = min(max(1, start_probe), max_probe)
    recall = evaluate(current)
    chosen = current
    chosen_recall = recall
    if recall < target_recall:
        # Geometric expansion reaches a usable probe within a few exact
        # evaluations even when the initial probe is very small.
        while current < max_probe and evaluations < 7:
            current = min(
                max_probe,
                max(current + 1, int(round(current * 1.6))),
            )
            recall = evaluate(current)
            chosen = current
            chosen_recall = recall
            if recall >= target_recall:
                break
    elif recall > target_recall + 0.02 and current > 1:
        candidate = max(1, current - step)
        candidate_recall = evaluate(candidate)
        if candidate_recall >= target_recall:
            chosen = candidate
            chosen_recall = candidate_recall

    backend.query_hits_window = saved_hits
    backend.query_hits_prev = saved_prev
    backend.query_temperature = saved_temperature
    cpu = (process_time_ns() - start_cpu) / 1e9
    return chosen, chosen_recall, cpu, evaluations


def _run_method(
    workload: Workload,
    truth: dict[int, np.ndarray],
    *,
    method_name: str,
    method: MaintenanceMethod,
    initial_nprobe: int,
    nlist: int,
    config: BenchConfig,
) -> list[WindowRecord]:
    backend = DynamicIVF(
        workload.base.shape[1],
        nlist,
        workload.max_points,
        seed=workload.seed,
        threads=config.threads,
    )
    initial_vectors = np.ascontiguousarray(
        workload.base[workload.initial_rows], dtype=np.float32
    )
    initial_ids = workload.base_ids[workload.initial_rows].astype(np.int64)
    build_cpu, _, build_wall_ms = _measure(
        lambda: backend.build(initial_vectors, initial_ids)
    )
    backend.set_prune_quantile(float(getattr(method, "prune_quantile", 1.0)))
    method.reset()

    reference_p95: float | None = None
    last_online_p95: float | None = None
    last_control_probe: int | None = None
    last_control_nlist: int | None = None
    updates_since = 0
    initial_live_size = len(workload.initial_rows)
    records: list[WindowRecord] = []
    for event in workload.events:
        insert_vectors = np.ascontiguousarray(
            workload.base[event.insert_rows], dtype=np.float32
        )
        insert_ids = workload.base_ids[event.insert_rows].astype(np.int64)

        update_start_wall = perf_counter_ns()
        update_start_cpu = process_time_ns()
        backend.reset_update_stats()
        if len(event.insert_rows):
            backend.insert(insert_vectors, insert_ids)
        # The S5 stream may delete a vector inserted in the same window.
        # Apply the event in insertion-then-deletion order, matching stream
        # construction and the order of the public benchmark workload.
        if len(event.delete_ids):
            backend.remove(event.delete_ids)
        update_cpu = (process_time_ns() - update_start_cpu) / 1e9
        update_wall_ms = (perf_counter_ns() - update_start_wall) / 1e6
        updates = len(event.insert_rows) + len(event.delete_ids)

        state_start = process_time_ns()
        state, state_cpu = backend.state(update_count=updates)
        if not method.requires_monitoring:
            state_cpu = 0.0
        diagnostic_cpu = (process_time_ns() - state_start) / 1e9 - state_cpu
        if diagnostic_cpu < 0:
            diagnostic_cpu = 0.0

        decision = method.decide(
            backend,
            state,
            window=event.window,
            updates=updates,
            updates_since=updates_since,
            last_p95_ms=last_online_p95,
            reference_p95_ms=reference_p95 or 0.0,
            budget_s=getattr(method, "budget_s", 0.0),
            initial_live_size=initial_live_size,
        )
        use_adaptive_prune = bool(
            decision.adaptive_prune or getattr(method, "adaptive_prune", False)
        )
        maintenance_cpu = maintenance_wall = 0.0
        action = "none"
        global_rebuild = False
        lists_modified = vectors_moved = clusters_created = clusters_removed = 0
        if decision.maintain:
            result, maintenance_cpu, maintenance_wall = _measure(
                lambda: method.maintain(backend, state)
            )
            action = result.action
            global_rebuild = result.global_rebuild
            lists_modified = result.lists_modified
            vectors_moved = result.vectors_moved
            clusters_created = result.clusters_created
            clusters_removed = result.clusters_removed
            updates_since = 0
        else:
            updates_since += updates

        online_cpu = online_mean = online_p95 = 0.0
        scanned_mean = candidate_mean = 0.0
        aps_target = getattr(method, "aps_target", None)
        planned_probe = min(
            int(backend.active.sum()),
            max(
                1,
                int(
                    round(
                        initial_nprobe
                        * backend.active.sum()
                        / max(backend.base_nlist, 1)
                    )
                ),
            ),
        )
        if decision.nprobe_multiplier != 1.0:
            planned_probe = min(
                int(backend.active.sum()),
                max(
                    planned_probe,
                    int(round(planned_probe * decision.nprobe_multiplier)),
                ),
            )
        control_cpu = 0.0
        control_recall = 0.0
        control_evals = 0
        monitor_source = getattr(method, "recall_monitor_source", "validation")
        if monitor_source == "online":
            monitor_rows = np.asarray(event.online_rows[:32], dtype=np.int64)
        else:
            monitor_rows = np.asarray(
                workload.metadata.get("monitor_rows", []), dtype=np.int64
            )
        control_period = max(
            1, int(getattr(method, "recall_control_period", 1))
        )
        control_due = (
            getattr(method, "recall_control", False)
            and event.window > 0
            and event.window % control_period == 0
            and len(monitor_rows) > 0
        )
        if (
            getattr(method, "recall_control", False)
            and not control_due
            and last_control_probe is not None
            and last_control_nlist is not None
        ):
            ratio = backend.active.sum() / max(last_control_nlist, 1)
            planned_probe = min(
                int(backend.active.sum()),
                max(planned_probe, int(round(last_control_probe * ratio))),
            )
        if control_due:
            monitor_queries = np.ascontiguousarray(
                workload.queries[monitor_rows], dtype=np.float32
            )
            max_control_probe = min(
                int(backend.active.sum()),
                max(planned_probe, planned_probe * 2),
            )
            planned_probe, control_recall, control_cpu, control_evals = (
                _control_probe_for_recall(
                    backend,
                    monitor_queries,
                    start_probe=planned_probe,
                    max_probe=max_control_probe,
                    target_recall=float(getattr(method, "recall_target", 0.90)),
                    k=config.k,
                    threads=config.threads,
                )
            )
            last_control_probe = planned_probe
            last_control_nlist = int(backend.active.sum())
        if event.window > 0 and len(event.online_rows):
            online_queries = np.ascontiguousarray(
                workload.queries[event.online_rows], dtype=np.float32
            )
            online, online_cpu, _ = _measure(
                lambda: (
                    backend.query_geometric_aps(
                        online_queries,
                        planned_probe,
                        target_recall=aps_target,
                        k=config.k,
                    )
                    if aps_target is not None
                    else backend.query(
                        online_queries,
                        planned_probe,
                        k=config.k,
                        adaptive_prune=use_adaptive_prune,
                    )
                )
            )
            online_mean = float(np.mean(online.latency_ms))
            online_p95 = float(np.percentile(online.latency_ms, 95))
            scanned_mean = float(np.mean(online.lists_scanned))
            candidate_mean = float(np.mean(online.candidates))
            last_online_p95 = online_p95

        eval_queries = np.ascontiguousarray(
            workload.queries[event.eval_rows], dtype=np.float32
        )
        eval_probe = planned_probe
        eval_result, eval_cpu, _ = _measure(
            lambda: (
                backend.query_geometric_aps(
                    eval_queries,
                    eval_probe,
                    target_recall=aps_target,
                    k=config.k,
                )
                if aps_target is not None
                else backend.query(
                    eval_queries,
                    eval_probe,
                    k=config.k,
                    adaptive_prune=use_adaptive_prune,
                )
            )
        )
        recall = recall_at_k(eval_result.ids, truth[event.window])
        eval_mean = float(np.mean(eval_result.latency_ms))
        eval_p95 = float(np.percentile(eval_result.latency_ms, 95))
        if reference_p95 is None:
            reference_p95 = eval_p95
        if hasattr(method, "accrue"):
            method.accrue(online_cpu)

        risk = float(np.max(state.list_scores)) if len(state.list_scores) else 0.0
        latency_slo = online_p95 > 1.2 * reference_p95
        records.append(
            WindowRecord(
                benchmark=workload.benchmark,
                dataset=workload.dataset,
                scenario=workload.scenario,
                workload_seed=workload.seed,
                workload_hash=workload.hash,
                method=method_name,
                window=event.window,
                build_cpu_s=float(build_cpu),
                build_wall_ms=float(build_wall_ms),
                live_size=backend.live_count,
                nlist=int(backend.active.sum()),
                nprobe=int(eval_probe),
                updates=updates,
                maintenance_called=bool(
                    decision.maintain
                    and action != "none"
                    and not action.endswith("_skip")
                ),
                maintenance_reason=decision.reason,
                maintenance_action=action,
                global_rebuild=bool(global_rebuild),
                lists_modified=int(lists_modified),
                vectors_moved=int(vectors_moved),
                clusters_created=int(clusters_created),
                clusters_removed=int(clusters_removed),
                risk=risk,
                size_cv=float(state.size_cv),
                size_max_ratio=float(state.size_max_ratio),
                residual_ratio=float(state.residual_ratio),
                centroid_drift_p95=float(state.centroid_drift_p95),
                query_shift=float(state.query_shift),
                access_hhi=float(state.access_hhi),
                update_topk_share=float(state.update_topk_share),
                update_hhi=float(state.update_hhi),
                update_cpu_s=float(update_cpu),
                monitor_cpu_s=float(state_cpu + control_cpu),
                diagnostic_cpu_s=float(diagnostic_cpu),
                maintenance_cpu_s=float(maintenance_cpu),
                online_cpu_s=float(online_cpu),
                eval_cpu_s=float(eval_cpu),
                maintenance_budget_s=float(getattr(method, "budget_s", 0.0)),
                adaptive_prune=use_adaptive_prune,
                control_recall=float(control_recall),
                control_probe_evals=int(control_evals),
                update_wall_ms=float(update_wall_ms),
                maintenance_wall_ms=float(maintenance_wall),
                online_mean_ms=float(online_mean),
                online_p95_ms=float(online_p95),
                eval_mean_ms=float(eval_mean),
                eval_p95_ms=float(eval_p95),
                recall=float(recall),
                lists_scanned_mean=float(scanned_mean),
                candidates_mean=float(candidate_mean),
                slo_violation=bool(recall < 0.90 or latency_slo),
            )
        )
    print(
        f"  {workload.benchmark}/{workload.scenario}/s{workload.seed} "
        f"{method_name}: build={build_cpu:.2f}s, windows={len(records)}, "
        f"maint={sum(r.maintenance_cpu_s for r in records):.2f}s, "
        f"calls={sum(r.maintenance_called for r in records)}"
    )
    return records


def _worker(task: tuple[str, str, int, str]) -> tuple[str, str, int, list[WindowRecord]]:
    key, method_name, nprobe, task_id = task
    workload = _WORKLOADS[key]
    truth = _TRUTH[key]
    assert _CONFIG is not None
    method = build_methods(
        [method_name],
        clock_period=_CONFIG.clock_period,
        max_partition_size=_CONFIG.max_partition_size,
        min_partition_size=_CONFIG.min_partition_size,
        shift_budget_fraction=_CONFIG.shift_budget_fraction,
    )[method_name]
    try:
        records = _run_method(
            workload,
            truth,
            method_name=method_name,
            method=method,
            initial_nprobe=nprobe,
            nlist=int(workload.metadata["nlist"]),
            config=_CONFIG,
        )
        return key, method_name, nprobe, records
    except Exception:
        print(f"FAILED {key} {method_name}\\n{traceback.format_exc()}")
        raise


def _calibrate(
    workload: Workload,
    spec: BenchmarkSpec,
    config: BenchConfig,
) -> tuple[int, dict[str, object]]:
    backend = DynamicIVF(
        workload.base.shape[1],
        spec.nlist,
        workload.max_points,
        seed=workload.seed,
        threads=config.threads,
    )
    initial_vectors = np.ascontiguousarray(
        workload.base[workload.initial_rows], dtype=np.float32
    )
    initial_ids = workload.base_ids[workload.initial_rows].astype(np.int64)
    backend.build(initial_vectors, initial_ids)
    queries, truth = calibration_queries(workload, spec, root=config.root)
    trials = []
    for nprobe in sorted(set(int(x) for x in spec.nprobes)):
        nprobe = min(nprobe, int(backend.active.sum()))
        result = backend.query(queries, nprobe, k=config.k)
        recall = recall_at_k(result.ids, truth)
        trials.append(
            {
                "nprobe": nprobe,
                "recall": float(recall),
                "p95_ms": float(np.percentile(result.latency_ms, 95)),
                "mean_ms": float(np.mean(result.latency_ms)),
            }
        )
    eligible = [row for row in trials if row["recall"] >= spec.target_recall]
    selected = (
        # The protocol selects the smallest scan width that reaches the target.
        # Choosing the lowest measured p95 is vulnerable to timing noise and
        # made the CANDOR calibration pick a larger nprobe on one run.
        min(eligible, key=lambda row: row["nprobe"])
        if eligible
        else max(trials, key=lambda row: row["recall"])
    )
    return int(selected["nprobe"]), {"selected": selected, "trials": trials}


def _summary(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    dynamic = frame[frame.window > 0].copy()
    summary = (
        dynamic.groupby(["benchmark", "scenario", "workload_seed", "method"])
        .agg(
            windows=("window", "size"),
            recall_mean=("recall", "mean"),
            recall_min=("recall", "min"),
            p95_median_ms=("online_p95_ms", "median"),
            p95_max_ms=("online_p95_ms", "max"),
            maintenance_cpu_s=("maintenance_cpu_s", "sum"),
            monitor_cpu_s=("monitor_cpu_s", "sum"),
            online_cpu_s=("online_cpu_s", "sum"),
            eval_cpu_s=("eval_cpu_s", "sum"),
            update_cpu_s=("update_cpu_s", "sum"),
            maintenance_calls=("maintenance_called", "sum"),
            global_rebuilds=("global_rebuild", "sum"),
            vectors_moved=("vectors_moved", "sum"),
            slo_rate=("slo_violation", "mean"),
            build_cpu_s=("build_cpu_s", "first"),
        )
        .reset_index()
    )
    summary["serving_cpu_s"] = (
        summary["maintenance_cpu_s"]
        + summary["monitor_cpu_s"]
        + summary["online_cpu_s"]
        + summary["update_cpu_s"]
    )
    aggregate = (
        summary.groupby(["benchmark", "scenario", "method"], as_index=False)
        .agg(
            seeds=("workload_seed", "nunique"),
            recall_median=("recall_mean", "median"),
            recall_min=("recall_min", "min"),
            p95_median=("p95_median_ms", "median"),
            p95_max_median=("p95_max_ms", "median"),
            maintenance_cpu_median_s=("maintenance_cpu_s", "median"),
            monitor_cpu_median_s=("monitor_cpu_s", "median"),
            serving_cpu_median_s=("serving_cpu_s", "median"),
            calls_median=("maintenance_calls", "median"),
            global_rebuilds_median=("global_rebuilds", "median"),
            slo_rate_median=("slo_rate", "median"),
            build_cpu_median_s=("build_cpu_s", "median"),
        )
        .sort_values(["benchmark", "scenario", "method"])
    )
    base = summary[summary.method == "Frozen"][
        ["benchmark", "scenario", "workload_seed", "recall_mean", "p95_median_ms"]
    ].rename(
        columns={"recall_mean": "frozen_recall", "p95_median_ms": "frozen_p95"}
    )
    paired = summary.merge(
        base, on=["benchmark", "scenario", "workload_seed"], how="left"
    )
    paired["recall_delta_pp"] = 100.0 * (
        paired.recall_mean - paired.frozen_recall
    )
    paired["p95_delta_pct"] = 100.0 * (
        paired.p95_median_ms / paired.frozen_p95.replace(0, np.nan) - 1.0
    )
    return summary, aggregate, paired


def _prediction_analysis(frame: pd.DataFrame) -> pd.DataFrame:
    from scipy.stats import spearmanr

    rows = []
    for (benchmark, scenario, seed, method), group in frame.groupby(
        ["benchmark", "scenario", "workload_seed", "method"]
    ):
        group = group.sort_values("window")
        group = group[group.window > 0]
        if len(group) < 5:
            continue
        risk = group.risk.to_numpy(dtype=float)
        size_cv = group.size_cv.to_numpy(dtype=float)
        drift = group.centroid_drift_p95.to_numpy(dtype=float)
        residual = group.residual_ratio.to_numpy(dtype=float)
        p95 = group.online_p95_ms.to_numpy(dtype=float)
        recall = group.recall.to_numpy(dtype=float)
        next_p95_ratio = np.full(len(p95), np.nan)
        next_p95_ratio[:-1] = p95[1:] / np.maximum(p95[:-1], 1e-9) - 1.0
        next_recall_delta = np.full(len(recall), np.nan)
        next_recall_delta[:-1] = recall[1:] - recall[:-1]
        for name, value in (
            ("risk", risk),
            ("size_cv", size_cv),
            ("drift", drift),
            ("residual", residual),
            ("update_topk_share", group.update_topk_share.to_numpy(dtype=float)),
        ):
            valid = np.isfinite(next_p95_ratio) & np.isfinite(value)
            rho_p95 = (
                float(spearmanr(value[valid], next_p95_ratio[valid]).statistic)
                if valid.sum() >= 4
                else np.nan
            )
            valid_r = np.isfinite(next_recall_delta) & np.isfinite(value)
            rho_recall = (
                float(spearmanr(value[valid_r], next_recall_delta[valid_r]).statistic)
                if valid_r.sum() >= 4
                else np.nan
            )
            rows.append(
                {
                    "benchmark": benchmark,
                    "scenario": scenario,
                    "seed": seed,
                    "method": method,
                    "signal": name,
                    "spearman_next_p95_change": rho_p95,
                    "spearman_next_recall_change": rho_recall,
                }
            )
    return pd.DataFrame(rows)


def run(config: BenchConfig, *, only: list[str] | None = None) -> Path:
    global _CONFIG
    _CONFIG = config
    out = Path(config.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "config.yaml").write_text(yaml.safe_dump(config.to_dict(), sort_keys=False))
    workloads: list[tuple[Workload, BenchmarkSpec]] = []
    for spec in config.specs:
        if only and spec.name not in only:
            continue
        print(f"building workload {spec.name} {spec.scenario} seed={spec.seed}")
        if spec.scenario.upper() == "CANDOR" or "candor" in spec.name.lower():
            workload = build_candor_sift_workload(spec, root=config.root)
        else:
            workload = build_prepared_workload(spec, root=config.root)
        workload.metadata["nlist"] = spec.nlist
        workloads.append((workload, spec))
    write_workload_manifest([item[0] for item in workloads], out / "workloads.json")

    tasks = []
    calibration: dict[str, object] = {}
    for workload, spec in workloads:
        print(
            f"computing exact truth {workload.benchmark}/{workload.scenario}/"
            f"s{workload.seed} ({len(workload.events)} windows)"
        )
        truth = load_or_compute_truth(
            workload,
            truth_root=out / "_truth",
            k=config.k,
            threads=max(16, config.threads * 4),
        )
        _WORKLOADS[workload.hash] = workload
        _TRUTH[workload.hash] = truth
        nprobe, report = _calibrate(workload, spec, config)
        calibration[workload.hash] = {
            "benchmark": workload.benchmark,
            "scenario": workload.scenario,
            "seed": workload.seed,
            **report,
        }
        for method_name in config.methods:
            tasks.append(
                (workload.hash, method_name, nprobe, f"{workload.hash}:{method_name}")
            )
    (out / "calibration.json").write_text(json.dumps(calibration, indent=2))

    all_records: list[WindowRecord] = []
    if config.workers <= 1:
        for task in tasks:
            _, _, _, records = _worker(task)
            all_records.extend(records)
    else:
        context = mp.get_context("fork")
        with ProcessPoolExecutor(
            max_workers=config.workers, mp_context=context
        ) as pool:
            futures = {pool.submit(_worker, task): task for task in tasks}
            for future in as_completed(futures):
                _, _, _, records = future.result()
                all_records.extend(records)
                frame = pd.DataFrame([asdict(record) for record in all_records])
                frame.to_csv(out / "window_records.csv", index=False)
    frame = pd.DataFrame([asdict(record) for record in all_records])
    frame.to_csv(out / "window_records.csv", index=False)
    summary, aggregate, paired = _summary(frame)
    summary.to_csv(out / "seed_summary.csv", index=False)
    aggregate.to_csv(out / "aggregate_summary.csv", index=False)
    paired.to_csv(out / "paired_to_frozen.csv", index=False)
    prediction = _prediction_analysis(frame)
    prediction.to_csv(out / "prediction_analysis.csv", index=False)
    status = {
        "status": "completed",
        "workloads": len(workloads),
        "methods": config.methods,
        "records": len(frame),
    }
    (out / "status.json").write_text(json.dumps(status, indent=2))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-bench")
    parser.add_argument("--config", required=True)
    parser.add_argument("--only", nargs="*", default=None)
    args = parser.parse_args()
    config = BenchConfig.load(args.config)
    print(f"running {len(config.specs)} workloads with {config.workers} workers")
    out = run(config, only=args.only)
    print(out)


if __name__ == "__main__":
    main()
