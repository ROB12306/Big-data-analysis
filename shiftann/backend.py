from __future__ import annotations

import hashlib
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import numpy as np
import torch

from .config import IndexConfig


@dataclass
class SearchBatch:
    ids: np.ndarray
    cpu_s: np.ndarray
    wall_ms: np.ndarray
    partitions_scanned: np.ndarray


@dataclass
class MaintenanceResult:
    cpu_s: float
    wall_ms: float
    n_splits: int
    n_deletes: int
    nlist_before: int
    nlist_after: int


class QuakeBackend:
    def __init__(self, config: IndexConfig):
        from quake import QuakeIndex

        self.config = config
        self.index = QuakeIndex()
        self.torch = torch
        torch.set_num_threads(config.threads)

    @staticmethod
    def _build_params(config: IndexConfig):
        from quake import IndexBuildParams

        params = IndexBuildParams()
        params.nlist = int(config.nlist)
        params.metric = "l2"
        params.use_gpu = False
        params.use_numa = False
        params.num_workers = 0
        params.num_merge_workers = max(1, min(8, config.threads))
        return params

    @staticmethod
    def _search_params(
        config: IndexConfig,
        nprobe: int,
        track_hits: bool,
        recall_target: float = -1.0,
    ):
        from quake import SearchParams

        params = SearchParams()
        params.k = 10
        params.nprobe = int(nprobe)
        params.num_threads = int(config.threads)
        params.recall_target = float(recall_target)
        params.track_hits = bool(track_hits)
        return params

    def build(self, vectors: np.ndarray, ids: np.ndarray) -> tuple[float, float]:
        start_wall = perf_counter_ns()
        start_cpu = process_time_ns()
        self.index.build(
            torch.from_numpy(np.ascontiguousarray(vectors, dtype=np.float32)),
            torch.from_numpy(np.ascontiguousarray(ids, dtype=np.int64)),
            self._build_params(self.config),
        )
        wall = (perf_counter_ns() - start_wall) / 1e6
        cpu = (process_time_ns() - start_cpu) / 1e9
        self._initialize_policy()
        return cpu, wall

    def load(self, path: str | Path) -> None:
        self.index.load(str(path), self._build_params(self.config))
        self._initialize_policy()

    def save(self, path: str | Path) -> None:
        self.index.save(str(path))

    def _initialize_policy(self) -> None:
        from quake import MaintenancePolicyParams

        policy = MaintenancePolicyParams()
        policy.window_size = int(self.config.quake_window_size)
        policy.min_partition_size = int(self.config.min_partition_size)
        policy.max_partition_size = int(self.config.max_partition_size)
        self.index.initialize_maintenance_policy(policy)

    def nlist(self) -> int:
        return int(self.index.nlist())

    def ntotal(self) -> int:
        return int(self.index.ntotal())

    def get_ids(self) -> np.ndarray:
        return self.index.get_ids().detach().cpu().numpy().reshape(-1).astype(np.int64)

    def add(self, vectors: np.ndarray, ids: np.ndarray) -> tuple[float, float]:
        start_wall = perf_counter_ns()
        start_cpu = process_time_ns()
        self.index.add(
            torch.from_numpy(np.ascontiguousarray(vectors, dtype=np.float32)),
            torch.from_numpy(np.ascontiguousarray(ids, dtype=np.int64)),
        )
        return (
            (process_time_ns() - start_cpu) / 1e9,
            (perf_counter_ns() - start_wall) / 1e6,
        )

    def remove(self, ids: np.ndarray) -> tuple[float, float]:
        start_wall = perf_counter_ns()
        start_cpu = process_time_ns()
        self.index.remove(torch.from_numpy(np.ascontiguousarray(ids, dtype=np.int64)))
        return (
            (process_time_ns() - start_cpu) / 1e9,
            (perf_counter_ns() - start_wall) / 1e6,
        )

    def search(
        self,
        queries: np.ndarray,
        nprobe: int,
        *,
        track_hits: bool,
        warmup: int = 3,
        repeats: int = 1,
        recall_target: float = -1.0,
    ) -> SearchBatch:
        if nprobe > self.nlist():
            raise ValueError(f"nprobe={nprobe} exceeds nlist={self.nlist()}")
        params = self._search_params(
            self.config, nprobe, track_hits, recall_target
        )
        tensors = [
            torch.from_numpy(np.ascontiguousarray(row[None, :], dtype=np.float32))
            for row in queries
        ]
        for query in tensors[:warmup]:
            self.index.search(query, params)
        all_ids: list[np.ndarray] = []
        all_cpu: list[float] = []
        all_wall: list[float] = []
        scanned: list[int] = []
        for query in tensors:
            start_wall = perf_counter_ns()
            start_cpu = process_time_ns()
            result = self.index.search(query, params)
            all_cpu.append((process_time_ns() - start_cpu) / 1e9)
            all_wall.append((perf_counter_ns() - start_wall) / 1e6)
            ids = result.ids.detach().cpu().numpy().reshape(-1).astype(np.int64)
            all_ids.append(ids)
            try:
                scanned.append(int(result.timing_info.partitions_scanned))
            except Exception:
                scanned.append(-1)
        return SearchBatch(
            ids=np.stack(all_ids),
            cpu_s=np.asarray(all_cpu, dtype=np.float64),
            wall_ms=np.asarray(all_wall, dtype=np.float64),
            partitions_scanned=np.asarray(scanned, dtype=np.int64),
        )

    def maintenance(self) -> MaintenanceResult:
        before = self.nlist()
        start_wall = perf_counter_ns()
        start_cpu = process_time_ns()
        info = self.index.maintenance()
        cpu = (process_time_ns() - start_cpu) / 1e9
        wall = (perf_counter_ns() - start_wall) / 1e6
        return MaintenanceResult(
            cpu_s=cpu,
            wall_ms=wall,
            n_splits=int(info.n_splits),
            n_deletes=int(info.n_deletes),
            nlist_before=before,
            nlist_after=self.nlist(),
        )


def build_or_load_initial(
    vectors: np.ndarray,
    ids: np.ndarray,
    config: IndexConfig,
    cache_dir: str | Path,
) -> tuple[QuakeBackend, float, float, str]:
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    digest.update(np.asarray(ids, dtype=np.int64).tobytes())
    digest.update(np.asarray(vectors.shape, dtype=np.int64).tobytes())
    digest.update(str(config.nlist).encode())
    cache = cache_dir / f"quake-{digest.hexdigest()[:16]}"
    backend = QuakeBackend(config)
    meta = cache.with_suffix(".json")
    if cache.exists() and meta.exists():
        backend.load(cache)
        return backend, 0.0, 0.0, str(cache)
    build_cpu, build_wall = backend.build(vectors, ids)
    tmp = cache.with_suffix(".tmp")
    backend.save(tmp)
    if cache.exists():
        if cache.is_dir():
            shutil.rmtree(cache)
        else:
            cache.unlink()
    os.replace(tmp, cache)
    meta.write_text(f'{{"build_cpu_s": {build_cpu}, "build_wall_ms": {build_wall}, "nlist": {backend.nlist()}}}')
    return backend, build_cpu, build_wall, str(cache)


def remove_tree(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)

