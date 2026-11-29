from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import numpy as np
import pandas as pd

from .backend import QuakeBackend, build_or_load_initial
from .config import RunConfig
from .data import exact_topk, load_dataset, recall_at_k
from .monitor import RegionMonitor, estimate_probe_gap
from .policies import (
    Clock,
    Frozen,
    PolicyContext,
    ScanOnly,
    ShiftArbitrate,
    ShiftMaint,
    UpdateGate,
)
from .streams import Stream, generate_streams


@dataclass
class WindowRecord:
    scenario: str
    stream_seed: int
    stream_hash: str
    method: str
    window: int
    live_size: int
    nlist: int
    nprobe: int
    base_probe: int
    maintenance_called: bool
    reason: str
    structural_action: bool
    n_splits: int
    n_deletes: int
    risk: float
    query_shift: float
    probe_gap: float
    probe_overlap: float
    update_cpu_s: float
    monitor_cpu_s: float
    probe_cpu_s: float
    maintenance_cpu_s: float
    online_cpu_s: float
    online_mean_ms: float
    online_p95_ms: float
    eval_recall: float
    eval_mean_ms: float
    eval_p95_ms: float
    eval_cpu_s: float
    maintenance_wall_ms: float


def calibrate_probe(
    data,
    backend: QuakeBackend,
    config: RunConfig,
    initial_rows: np.ndarray,
) -> dict[str, float]:
    rows = data.validation[: min(500, len(data.validation))]
    queries = np.ascontiguousarray(data.queries[rows], dtype=np.float32)
    live_rows = initial_rows
    live = np.ascontiguousarray(data.base[live_rows], dtype=np.float32)
    truth = exact_topk(live, data.base_ids[live_rows], queries, 10, threads=max(8, config.index.threads))
    trials = []
    for probe in config.index.nprobes:
        if probe > backend.nlist():
            continue
        result = backend.search(queries, probe, track_hits=False, warmup=3)
        recall = recall_at_k(result.ids, truth)
        trials.append(
            {
                "nprobe": probe,
                "recall": recall,
                "mean_ms": float(np.mean(result.wall_ms)),
                "p95_ms": float(np.percentile(result.wall_ms, 95)),
            }
        )
    eligible = [row for row in trials if row["recall"] >= config.index.target_recall]
    selected = min(eligible, key=lambda row: (row["p95_ms"], row["nprobe"])) if eligible else None
    if selected is None:
        selected = max(trials, key=lambda row: row["recall"])
    return {"selected": selected, "trials": trials}


def make_policies(config: RunConfig, budget_fraction: float, clock_period: int):
    return {
        "Frozen": Frozen(),
        "Clock": Clock(clock_period),
        "ScanOnly": ScanOnly(2.0),
        "UpdateGate": UpdateGate(threshold=config.update_threshold, period=clock_period),
        "SHIFT-Maint": ShiftMaint(period=clock_period),
        "SHIFT-Arbitrate": ShiftArbitrate(period=clock_period),
    }


def precompute_truth(
    data, stream: Stream, config: RunConfig, cache_dir: Path | None = None
) -> dict[int, np.ndarray]:
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache = cache_dir / f"truth-{stream.hash}.npz"
        if cache.exists():
            with np.load(cache, allow_pickle=False) as handle:
                return {
                    event.window: handle[f"w{event.window:03d}"].astype(np.int64)
                    for event in stream.events
                }
    truth: dict[int, np.ndarray] = {}
    for event in stream.events:
        live_vectors = np.ascontiguousarray(
            data.base[data.rows_for_ids(event.live_ids)], dtype=np.float32
        )
        truth[event.window] = exact_topk(
            live_vectors,
            event.live_ids,
            np.ascontiguousarray(data.queries[event.eval_rows], dtype=np.float32),
            10,
            threads=max(8, config.index.threads),
        )
    if cache_dir is not None:
        np.savez_compressed(
            cache_dir / f"truth-{stream.hash}.npz",
            **{f"w{window:03d}": value for window, value in truth.items()},
        )
    return truth


def run_stream(
    data,
    stream: Stream,
    method: str,
    policy,
    backend_cache: Path,
    initial_probe: int,
    config: RunConfig,
    truth: dict[int, np.ndarray],
) -> tuple[list[WindowRecord], dict[str, object]]:
    initial_rows = stream.initial_rows
    initial_vectors = np.ascontiguousarray(data.base[initial_rows], dtype=np.float32)
    initial_ids = data.base_ids[initial_rows].astype(np.int64)
    backend, build_cpu, build_wall, cache_path = build_or_load_initial(
        initial_vectors, initial_ids, config.index, backend_cache
    )
    monitor = None
    if method.startswith("SHIFT"):
        monitor = RegionMonitor(
            data.monitor_centroids,
            initial_vectors,
            initial_ids,
        )
    since_maintenance = 999
    updates_since_call = 0
    reference_p95 = 0.0
    last_online_p95: float | None = None
    records: list[WindowRecord] = []
    exact_truth = truth
    eval_vectors = data.queries
    online_vectors = data.queries
    online_regions = data.query_regions

    for event in stream.events:
        window = event.window
        update_start = process_time_ns()
        insert_cpu = delete_cpu = 0.0
        if len(event.delete_ids):
            delete_cpu, _ = backend.remove(event.delete_ids)
        if len(event.insert_rows):
            insert_cpu, _ = backend.add(
                np.ascontiguousarray(data.base[event.insert_rows], dtype=np.float32),
                data.base_ids[event.insert_rows].astype(np.int64),
            )
        update_cpu = insert_cpu + delete_cpu + (process_time_ns() - update_start) / 1e9

        risk = query_shift = gap = overlap = monitor_cpu = probe_cpu = 0.0
        growth = 0.0
        if monitor is not None and window > 0:
            risk_est, monitor_cpu = monitor.observe(
                np.ascontiguousarray(data.base[event.insert_rows], dtype=np.float32),
                data.base_ids[event.insert_rows].astype(np.int64),
                event.delete_ids,
                event.online_rows,
                online_regions,
            )
            risk = risk_est.risk
            query_shift = risk_est.query_shift
            growth = risk_est.global_growth
            if method == "SHIFT-Arbitrate":
                probe_est, probe_cpu = estimate_probe_gap(
                    backend,
                    np.ascontiguousarray(online_vectors[event.online_rows], dtype=np.float32),
                    initial_probe,
                    delta=max(4, initial_probe),
                    sample=12,
                    seed=stream.seed + window,
                )
                gap = probe_est.deep_gain
                overlap = probe_est.base_overlap

        context = PolicyContext(
            window=window,
            base_probe=initial_probe,
            max_probe=backend.nlist(),
            nlist=backend.nlist(),
            risk=risk,
            probe_gap=gap,
            extra_probe_cpu_per_query=None,
            since_maintenance=since_maintenance,
            reference_p95_ms=reference_p95,
            last_online_p95_ms=last_online_p95,
            global_growth=growth,
            updates_since_call=updates_since_call,
        )
        decision = policy.decide(context)
        maintenance_cpu = maintenance_wall = 0.0
        n_splits = n_deletes = 0
        structural = False
        if decision.maintain:
            before = backend.nlist()
            maintenance = backend.maintenance()
            maintenance_cpu = maintenance.cpu_s
            maintenance_wall = maintenance.wall_ms
            n_splits = maintenance.n_splits
            n_deletes = maintenance.n_deletes
            structural = bool(n_splits or n_deletes or before != maintenance.nlist_after)
            since_maintenance = 0
            updates_since_call = 0
        else:
            since_maintenance += 1
            updates_since_call += len(event.insert_rows) + len(event.delete_ids)

        nprobe = min(decision.nprobe, backend.nlist())
        if window == 0:
            online = None
            online_cpu = online_mean = online_p95 = 0.0
        else:
            online = backend.search(
                np.ascontiguousarray(online_vectors[event.online_rows], dtype=np.float32),
                nprobe,
                track_hits=True,
                warmup=3,
            )
            online_cpu = float(online.cpu_s.sum())
            online_mean = float(np.mean(online.wall_ms))
            online_p95 = float(np.percentile(online.wall_ms, 95))

        eval_start = process_time_ns()
        eval_result = backend.search(
            np.ascontiguousarray(eval_vectors[event.eval_rows], dtype=np.float32),
            nprobe,
            track_hits=False,
            warmup=3,
        )
        eval_cpu = (process_time_ns() - eval_start) / 1e9
        eval_recall = recall_at_k(eval_result.ids, exact_truth[window])
        if window == 0:
            reference_p95 = float(np.percentile(eval_result.wall_ms, 95))
        if window > 0:
            last_online_p95 = online_p95

        records.append(
            WindowRecord(
                scenario=stream.scenario,
                stream_seed=stream.seed,
                stream_hash=stream.hash,
                method=method,
                window=window,
                live_size=len(event.live_ids),
                nlist=backend.nlist(),
                nprobe=nprobe,
                base_probe=initial_probe,
                maintenance_called=bool(decision.maintain),
                reason=decision.reason,
                structural_action=structural,
                n_splits=n_splits,
                n_deletes=n_deletes,
                risk=float(risk),
                query_shift=float(query_shift),
                probe_gap=float(gap),
                probe_overlap=float(overlap),
                update_cpu_s=float(update_cpu),
                monitor_cpu_s=float(monitor_cpu),
                probe_cpu_s=float(probe_cpu),
                maintenance_cpu_s=float(maintenance_cpu),
                online_cpu_s=float(online_cpu),
                online_mean_ms=float(online_mean),
                online_p95_ms=float(online_p95),
                eval_recall=float(eval_recall),
                eval_mean_ms=float(np.mean(eval_result.wall_ms)),
                eval_p95_ms=float(np.percentile(eval_result.wall_ms, 95)),
                eval_cpu_s=float(eval_cpu),
                maintenance_wall_ms=float(maintenance_wall),
            )
        )
    meta = {
        "method": method,
        "cache": cache_path,
        "build_cpu_s": build_cpu,
        "build_wall_ms": build_wall,
        "initial_probe": initial_probe,
        "initial_nlist": initial_ids.size,
    }
    del backend
    return records, meta


def run(config: RunConfig, *, limit_streams: int | None = None) -> Path:
    out = Path(config.out_dir) / config.run_name
    out.mkdir(parents=True, exist_ok=True)
    config.save(out / "config.yaml")
    data = load_dataset(config.data.name, config.data.root)
    shared_cache = Path(config.out_dir) / "_cache"

    streams = generate_streams(data, config.stream)
    if limit_streams is not None:
        streams = dict(list(streams.items())[:limit_streams])
    all_records: list[WindowRecord] = []
    stream_meta = []
    for index, ((scenario, seed), stream) in enumerate(streams.items()):
        stream_meta.append(stream.metadata)
        print(f"[{index + 1}/{len(streams)}] computing exact truth for {scenario} seed={seed}")
        truth = precompute_truth(data, stream, config, Path(config.out_dir) / "_truth")
        initial_vectors = np.ascontiguousarray(
            data.base[stream.initial_rows], dtype=np.float32
        )
        initial_ids = data.base_ids[stream.initial_rows].astype(np.int64)
        backend, _, _, _ = build_or_load_initial(
            initial_vectors, initial_ids, config.index, shared_cache
        )
        probe_report = calibrate_probe(data, backend, config, stream.initial_rows)
        (out / f"probe_calibration_{scenario}_{seed}.json").write_text(
            json.dumps(probe_report, indent=2)
        )
        initial_probe = int(probe_report["selected"]["nprobe"])
        del backend
        if config.budget_fractions:
            budget_fraction = config.budget_fractions[0]
        else:
            budget_fraction = 0.0
        clock_period = config.clock_periods[0] if config.clock_periods else 4
        policies = make_policies(config, budget_fraction, clock_period)
        for method in config.methods:
            policy = policies[method]
            records, meta = run_stream(
                data,
                stream,
                method,
                policy,
                shared_cache,
                initial_probe,
                config,
                truth,
            )
            all_records.extend(records)
            print(
                f"[{index + 1}/{len(streams)}] {scenario} seed={seed} {method}: "
                f"{sum(r.maintenance_called for r in records)} maintenance calls"
            )
            pd.DataFrame([asdict(r) for r in all_records]).to_csv(
                out / "window_records.csv", index=False
            )
    summary = pd.DataFrame([asdict(r) for r in all_records])
    summary.to_csv(out / "window_records.csv", index=False)
    summary.groupby(["scenario", "method"]).agg(
        recall_mean=("eval_recall", "mean"),
        recall_min=("eval_recall", "min"),
        p95_median=("eval_p95_ms", "median"),
        maintenance_cpu=("maintenance_cpu_s", "sum"),
        monitor_cpu=("monitor_cpu_s", "sum"),
        probe_cpu=("probe_cpu_s", "sum"),
        online_cpu=("online_cpu_s", "sum"),
        calls=("maintenance_called", "sum"),
    ).reset_index().to_csv(out / "summary.csv", index=False)
    (out / "streams.json").write_text(json.dumps(stream_meta, indent=2))
    (out / "status.json").write_text(
        json.dumps(
            {
                "status": "completed",
                "streams": len(streams),
                "records": len(all_records),
            },
            indent=2,
        )
    )
    return out

