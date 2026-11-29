from __future__ import annotations

from dataclasses import dataclass
from time import process_time_ns

import numpy as np

from .backend import QuakeBackend
from .data import assign_regions


@dataclass
class RiskEstimate:
    risk: float
    query_shift: float
    global_growth: float
    region_cv: float
    weighted_growth: float
    weighted_residual: float


class RegionMonitor:
    """Causal O(R) monitor over a fixed region map."""

    def __init__(
        self,
        centroids: np.ndarray,
        initial_vectors: np.ndarray,
        initial_ids: np.ndarray,
        *,
        alpha: float = 0.5,
        beta: float = 0.5,
        smoothing: float = 1.0,
    ):
        self.centroids = np.ascontiguousarray(centroids, dtype=np.float32)
        self.n = len(centroids)
        self.counts = np.zeros(self.n, dtype=np.int64)
        self.sums = np.zeros(self.n, dtype=np.float64)
        self.live: dict[int, tuple[int, float]] = {}
        self.alpha = alpha
        self.beta = beta
        self.smoothing = smoothing
        self._add(initial_vectors, initial_ids)
        self.ref_counts = self.counts.copy()
        self.ref_residual = self._mean_residual()
        self.ref_share = (self.ref_counts + smoothing) / (
            self.ref_counts.sum() + smoothing * self.n
        )
        self._last_query_share: np.ndarray | None = None

    def _assign(self, vectors: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return assign_regions(vectors, self.centroids)

    def _mean_residual(self) -> np.ndarray:
        return np.divide(
            self.sums,
            self.counts,
            out=np.zeros(self.n, dtype=np.float64),
            where=self.counts > 0,
        )

    def _add(self, vectors: np.ndarray, ids: np.ndarray) -> None:
        if len(ids) == 0:
            return
        labels, errors = self._assign(vectors)
        for id_, label, error in zip(ids, labels, errors):
            key = int(id_)
            if key in self.live:
                raise ValueError(f"duplicate live ID {key}")
            lab = int(label)
            err = float(error)
            self.live[key] = (lab, err)
            self.counts[lab] += 1
            self.sums[lab] += err

    def _remove(self, ids: np.ndarray) -> None:
        for id_ in ids:
            label, error = self.live.pop(int(id_))
            self.counts[label] -= 1
            self.sums[label] -= error

    def observe(
        self,
        insert_vectors: np.ndarray,
        insert_ids: np.ndarray,
        delete_ids: np.ndarray,
        online_query_rows: np.ndarray,
        online_query_regions: np.ndarray,
    ) -> tuple[RiskEstimate, float]:
        start = process_time_ns()
        self._add(insert_vectors, insert_ids)
        self._remove(delete_ids)
        q = np.bincount(online_query_regions[online_query_rows], minlength=self.n).astype(float)
        if q.sum() == 0:
            q = np.ones(self.n, dtype=float)
        q /= q.sum()
        share = (self.counts + self.smoothing) / (
            self.counts.sum() + self.smoothing * self.n
        )
        residual = self._mean_residual()
        growth = np.maximum(0.0, share / np.maximum(self.ref_share, 1e-12) - 1.0)
        residual_drift = np.maximum(
            0.0, residual / np.maximum(self.ref_residual, 1e-12) - 1.0
        )
        residual_drift[self.counts == 0] = 0.0
        query_shift = (
            float(0.5 * np.abs(q - self._last_query_share).sum())
            if self._last_query_share is not None
            else 0.0
        )
        self._last_query_share = q
        weighted_growth = float(q @ growth)
        weighted_residual = float(q @ residual_drift)
        risk = float(self.alpha * weighted_growth + self.beta * weighted_residual)
        cpu = (process_time_ns() - start) / 1e9
        return (
            RiskEstimate(
                risk=risk,
                query_shift=query_shift,
                global_growth=float(self.counts.sum() / self.ref_counts.sum() - 1.0),
                region_cv=float(self.counts.std() / max(self.counts.mean(), 1e-12)),
                weighted_growth=weighted_growth,
                weighted_residual=weighted_residual,
            ),
            cpu,
        )


@dataclass
class ProbeEstimate:
    base_overlap: float
    deep_gain: float
    extra_cpu_s_per_query: float
    base_cpu_s_per_query: float
    deep_cpu_s_per_query: float


def estimate_probe_gap(
    backend: QuakeBackend,
    queries: np.ndarray,
    base_probe: int,
    *,
    delta: int,
    sample: int = 24,
    seed: int = 42,
) -> tuple[ProbeEstimate, float]:
    start = process_time_ns()
    if len(queries) == 0:
        raise ValueError("empty probe query sample")
    rng = np.random.default_rng(seed)
    count = min(sample, len(queries))
    rows = rng.choice(len(queries), count, replace=False)
    sample_queries = np.ascontiguousarray(queries[rows], dtype=np.float32)
    p1 = min(backend.nlist(), base_probe)
    p2 = min(backend.nlist(), base_probe + max(1, delta))
    base = backend.search(sample_queries, p1, track_hits=False, warmup=0)
    deep = backend.search(sample_queries, p2, track_hits=False, warmup=0)
    overlap = 0.0
    for left, right in zip(base.ids, deep.ids):
        overlap += len(set(left.tolist()) & set(right.tolist()))
    overlap /= max(1, base.ids.size)
    deep_gain = 1.0 - overlap
    base_cpu = float(np.mean(base.cpu_s))
    deep_cpu = float(np.mean(deep.cpu_s))
    cpu = (process_time_ns() - start) / 1e9
    return (
        ProbeEstimate(
            base_overlap=overlap,
            deep_gain=deep_gain,
            extra_cpu_s_per_query=max(0.0, deep_cpu - base_cpu),
            base_cpu_s_per_query=base_cpu,
            deep_cpu_s_per_query=deep_cpu,
        ),
        cpu,
    )

