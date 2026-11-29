from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import faiss
import h5py
import numpy as np

from shiftann.config import StreamConfig
from shiftann.data import load_dataset
from shiftann.streams import generate_streams


@dataclass
class BenchEvent:
    window: int
    insert_rows: np.ndarray
    delete_ids: np.ndarray
    online_rows: np.ndarray
    eval_rows: np.ndarray
    live_ids: np.ndarray


@dataclass
class Workload:
    benchmark: str
    dataset: str
    scenario: str
    seed: int
    base: np.ndarray
    queries: np.ndarray
    base_ids: np.ndarray
    initial_rows: np.ndarray
    events: list[BenchEvent]
    hash: str
    max_points: int
    metadata: dict[str, object] = field(default_factory=dict)
    _id_order: np.ndarray | None = field(default=None, init=False, repr=False)
    _sorted_ids: np.ndarray | None = field(default=None, init=False, repr=False)

    def rows_for_ids(self, ids: np.ndarray) -> np.ndarray:
        ids = np.asarray(ids, dtype=np.int64)
        if self._id_order is None:
            if np.array_equal(
                self.base_ids, np.arange(len(self.base_ids), dtype=np.int64)
            ):
                self._id_order = np.arange(len(self.base_ids), dtype=np.int64)
                self._sorted_ids = self.base_ids
            else:
                self._id_order = np.argsort(self.base_ids)
                self._sorted_ids = self.base_ids[self._id_order]
        order = self._id_order
        sorted_ids = self._sorted_ids
        pos = np.searchsorted(sorted_ids, ids)
        if pos.size and int(pos.max()) >= len(sorted_ids):
            raise KeyError("unknown live ID")
        if not np.array_equal(sorted_ids[pos], ids):
            raise KeyError("unknown live ID")
        return order[pos]


@dataclass
class BenchmarkSpec:
    name: str
    dataset: str
    scenario: str
    seed: int
    windows: int
    initial_size: int
    inserts_per_window: int
    online_per_window: int
    eval_queries: int
    hotspot_fraction: float
    drift_start: int
    eval_pool: str = "test"
    nlist: int = 512
    nprobes: tuple[int, ...] = (8, 10, 12, 16, 24, 32, 48, 64)
    target_recall: float = 0.90
    calibration_queries: int = 300
    candor_initial: int = 50_000
    candor_step: int = 50_000


def _hash_workload(
    benchmark: str,
    scenario: str,
    seed: int,
    initial_rows: np.ndarray,
    events: list[BenchEvent],
) -> str:
    digest = hashlib.sha256()
    digest.update(f"{benchmark}|{scenario}|{seed}".encode())
    for array in (
        initial_rows,
        *[event.insert_rows for event in events],
        *[event.delete_ids for event in events],
        *[event.online_rows for event in events],
        *[event.eval_rows for event in events],
    ):
        arr = np.asarray(array, dtype=np.int64)
        digest.update(np.asarray(arr.shape, dtype=np.int64).tobytes())
        digest.update(arr.tobytes())
    return digest.hexdigest()


def build_prepared_workload(
    spec: BenchmarkSpec,
    *,
    root: str = "data",
) -> Workload:
    data = load_dataset(spec.dataset, root)
    stream_config = StreamConfig(
        scenarios=[spec.scenario],
        seeds=[spec.seed],
        windows=spec.windows,
        inserts_per_window=spec.inserts_per_window,
        online_per_window=spec.online_per_window,
        eval_queries=spec.eval_queries,
        hotspot_fraction=spec.hotspot_fraction,
        drift_start=spec.drift_start,
        initial_size=spec.initial_size,
        eval_pool=spec.eval_pool,
    )
    streams = generate_streams(data, stream_config)
    stream = streams[(spec.scenario, spec.seed)]
    events = [
        BenchEvent(
            window=event.window,
            insert_rows=event.insert_rows,
            delete_ids=event.delete_ids,
            online_rows=event.online_rows,
            eval_rows=event.eval_rows,
            live_ids=event.live_ids,
        )
        for event in stream.events
    ]
    return Workload(
        benchmark=spec.name,
        dataset=spec.dataset,
        scenario=spec.scenario,
        seed=spec.seed,
        base=data.base,
        queries=data.queries,
        base_ids=data.base_ids,
        initial_rows=stream.initial_rows,
        events=events,
        hash=_hash_workload(
            spec.name, spec.scenario, spec.seed, stream.initial_rows, events
        ),
        max_points=len(data.base),
        metadata={
            "source": str(data.path),
            "hotspot_group": list(stream.hotspot_group),
            "future_rows": int(len(stream.future_rows)),
            "monitor_rows": np.sort(data.validation[:32]).tolist(),
        },
    )


def build_candor_sift_workload(
    spec: BenchmarkSpec,
    *,
    root: str = "data",
) -> Workload:
    """CANDOR-Bench runbook protocol on sequential SIFT-1M.

    The official SIFT runbook initialises 50K points and then inserts the
    remaining 950K points in 2.5K batches. We checkpoint every 50K inserts so
    that maintenance policies can be compared under the same event stream.
    """
    raw = Path(root) / "raw" / "sift-128-euclidean.hdf5"
    if not raw.exists():
        raise FileNotFoundError(raw)
    with h5py.File(raw, "r") as handle:
        base = np.asarray(handle["train"], dtype=np.float32)
        queries = np.asarray(handle["test"], dtype=np.float32)
    if base.shape != (1_000_000, 128):
        raise ValueError(f"unexpected CANDOR SIFT shape {base.shape}")
    initial = min(spec.candor_initial, len(base))
    step = spec.candor_step
    windows = (len(base) - initial) // step
    if windows <= 0:
        raise ValueError("CANDOR step leaves no streaming windows")

    rng = np.random.default_rng(spec.seed)
    query_order = rng.permutation(len(queries))
    n_cal = min(spec.calibration_queries, len(query_order) // 4)
    n_online = min(600, (len(query_order) - n_cal) // 2)
    n_eval = min(spec.eval_queries, len(query_order) - n_cal - n_online)
    online_rows = np.sort(query_order[n_cal : n_cal + n_online])
    eval_rows = np.sort(query_order[n_cal + n_online : n_cal + n_online + n_eval])

    initial_rows = np.arange(initial, dtype=np.int64)
    events: list[BenchEvent] = []
    active = initial_rows.copy()
    events.append(
        BenchEvent(
            window=0,
            insert_rows=np.empty(0, dtype=np.int64),
            delete_ids=np.empty(0, dtype=np.int64),
            online_rows=np.empty(0, dtype=np.int64),
            eval_rows=eval_rows,
            live_ids=active.copy(),
        )
    )
    for window in range(1, windows + 1):
        start = initial + (window - 1) * step
        stop = min(initial + window * step, len(base))
        insert_rows = np.arange(start, stop, dtype=np.int64)
        active = np.concatenate([active, insert_rows])
        events.append(
            BenchEvent(
                window=window,
                insert_rows=insert_rows,
                delete_ids=np.empty(0, dtype=np.int64),
                online_rows=online_rows,
                eval_rows=eval_rows,
                live_ids=active.copy(),
            )
        )
    return Workload(
        benchmark=spec.name,
        dataset="sift",
        scenario="CANDOR",
        seed=spec.seed,
        base=base,
        queries=queries,
        base_ids=np.arange(len(base), dtype=np.int64),
        initial_rows=initial_rows,
        events=events,
        hash=_hash_workload(
            spec.name, "CANDOR", spec.seed, initial_rows, events
        ),
        max_points=len(base),
        metadata={
            "protocol": "CANDOR-Bench runbook (SIFT 50K initial, 950K inserts)",
            "calibration_rows": np.sort(query_order[:n_cal]).tolist(),
            "online_rows": online_rows.tolist(),
            "eval_rows": eval_rows.tolist(),
            "monitor_rows": np.sort(query_order[:n_cal][:32]).tolist(),
            "official_harness": False,
        },
    )


def exact_live_truth(
    workload: Workload,
    *,
    k: int = 10,
    threads: int = 32,
) -> dict[int, np.ndarray]:
    faiss.omp_set_num_threads(max(1, threads))
    truth: dict[int, np.ndarray] = {}
    for event in workload.events:
        live_rows = workload.rows_for_ids(event.live_ids)
        vectors = np.ascontiguousarray(workload.base[live_rows], dtype=np.float32)
        index = faiss.IndexFlatL2(vectors.shape[1])
        index.add(vectors)
        eval_queries = np.ascontiguousarray(
            workload.queries[event.eval_rows], dtype=np.float32
        )
        _, labels = index.search(eval_queries, int(k))
        if labels.size and int(labels.max()) >= len(event.live_ids):
            raise RuntimeError("invalid exact-search row")
        truth[event.window] = np.asarray(event.live_ids)[labels].astype(np.int64)
    return truth


def truth_path(workload: Workload, truth_root: str | Path, k: int = 10) -> Path:
    return Path(truth_root) / f"truth-{workload.hash}-k{k}.npz"


def load_or_compute_truth(
    workload: Workload,
    *,
    truth_root: str | Path,
    k: int = 10,
    threads: int = 32,
) -> dict[int, np.ndarray]:
    path = truth_path(workload, truth_root, k)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        with np.load(path, allow_pickle=False) as handle:
            return {
                event.window: handle[f"w{event.window:03d}"].astype(np.int64)
                for event in workload.events
            }
    truth = exact_live_truth(workload, k=k, threads=threads)
    np.savez_compressed(
        path,
        **{f"w{window:03d}": value for window, value in truth.items()},
    )
    return truth


def calibration_queries(
    workload: Workload, spec: BenchmarkSpec, *, root: str = "data"
) -> tuple[np.ndarray, np.ndarray]:
    if workload.scenario == "CANDOR":
        rows = np.asarray(workload.metadata["calibration_rows"], dtype=np.int64)
    else:
        data = load_dataset(workload.dataset, root)
        rows = data.validation[: spec.calibration_queries]
    rows = rows[: spec.calibration_queries]
    queries = np.ascontiguousarray(workload.queries[rows], dtype=np.float32)
    initial_rows = workload.initial_rows
    vectors = np.ascontiguousarray(workload.base[initial_rows], dtype=np.float32)
    ids = workload.base_ids[initial_rows]
    faiss.omp_set_num_threads(16)
    index = faiss.IndexFlatL2(vectors.shape[1])
    index.add(vectors)
    _, labels = index.search(queries, 10)
    return queries, ids[labels].astype(np.int64)


def workload_to_json(workload: Workload) -> dict[str, object]:
    return {
        "benchmark": workload.benchmark,
        "dataset": workload.dataset,
        "scenario": workload.scenario,
        "seed": workload.seed,
        "hash": workload.hash,
        "initial": len(workload.initial_rows),
        "windows": len(workload.events) - 1,
        "max_points": workload.max_points,
        "metadata": workload.metadata,
        "events": [
            {
                "window": event.window,
                "inserts": len(event.insert_rows),
                "deletes": len(event.delete_ids),
                "online": len(event.online_rows),
                "eval": len(event.eval_rows),
                "live": len(event.live_ids),
            }
            for event in workload.events
        ],
    }


def write_workload_manifest(workloads: list[Workload], path: str | Path) -> None:
    Path(path).write_text(
        json.dumps([workload_to_json(item) for item in workloads], indent=2)
    )
