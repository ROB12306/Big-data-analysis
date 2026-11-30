from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter_ns, process_time_ns

import faiss
import numpy as np
from scipy.special import betainc


@dataclass
class QueryResult:
    ids: np.ndarray
    distances: np.ndarray
    latency_ms: np.ndarray
    lists_scanned: np.ndarray
    candidates: np.ndarray


@dataclass
class GroupedQueryResult:
    ids: np.ndarray
    distances: np.ndarray
    cpu_s: float
    wall_ms: float
    lists_scanned_mean: float
    candidates_mean: float


@dataclass
class MaintenanceResult:
    action: str
    cpu_s: float
    wall_ms: float
    lists_before: int
    lists_after: int
    lists_modified: int
    vectors_moved: int
    clusters_created: int
    clusters_removed: int
    global_rebuild: bool = False


@dataclass
class IndexState:
    nlist: int
    live_size: int
    size_cv: float
    size_max_ratio: float
    residual_mean: float
    residual_ratio: float
    centroid_drift_mean: float
    centroid_drift_p95: float
    query_shift: float
    query_entropy: float
    access_hhi: float
    update_topk_share: float
    update_hhi: float
    update_fraction: float
    list_sizes: np.ndarray
    list_scores: np.ndarray


class DynamicIVF:
    """Mutable IVF-Flat backend shared by every maintenance baseline.

    The backend stores vectors exactly, keeps tombstones for deletes, and
    exposes local split/merge/reindex primitives. Keeping this implementation
    common is important: it makes maintenance-policy comparisons differ only
    in when and where partitions are repaired, not in the underlying index.
    """

    def __init__(
        self,
        dim: int,
        nlist: int,
        max_points: int,
        *,
        seed: int = 42,
        threads: int = 4,
        max_nlist: int | None = None,
    ):
        self.dim = int(dim)
        self.base_nlist = int(nlist)
        self.max_nlist = int(max_nlist or max(nlist, int(round(nlist * 2))))
        self.max_points = int(max_points)
        self.seed = int(seed)
        self.threads = max(1, int(threads))
        self.rng = np.random.default_rng(seed)
        faiss.omp_set_num_threads(self.threads)

        self.vectors = np.empty((self.max_points, self.dim), dtype=np.float32)
        self.ids = np.full(self.max_points, -1, dtype=np.int64)
        self.alive = np.zeros(self.max_points, dtype=bool)
        self.residuals = np.zeros(self.max_points, dtype=np.float32)
        self.assignment = np.full(self.max_points, -1, dtype=np.int32)
        self.n = 0
        self.live_count = 0
        self.pos_by_id: dict[int, int] = {}

        self.centroids = np.zeros((self.max_nlist, self.dim), dtype=np.float32)
        self.centroid_norm = np.zeros(self.max_nlist, dtype=np.float32)
        self.active = np.zeros(self.max_nlist, dtype=bool)
        self.lists: list[np.ndarray] = [
            np.empty(0, dtype=np.int64) for _ in range(self.max_nlist)
        ]
        self.counts = np.zeros(self.max_nlist, dtype=np.int64)
        self.sums = np.zeros((self.max_nlist, self.dim), dtype=np.float64)
        self.residual_sums = np.zeros(self.max_nlist, dtype=np.float64)
        self.max_radius = np.zeros(self.max_nlist, dtype=np.float32)
        self.prune_radius = np.zeros(self.max_nlist, dtype=np.float32)
        self.prune_quantile = 1.0
        self.query_hits_window = np.zeros(self.max_nlist, dtype=np.int64)
        self.query_hits_prev = np.zeros(self.max_nlist, dtype=np.int64)
        self.update_hits_window = np.zeros(self.max_nlist, dtype=np.int64)
        self.delete_hits_window = np.zeros(self.max_nlist, dtype=np.int64)
        self.query_temperature = np.zeros(self.max_nlist, dtype=np.float64)
        self.reference_centroids: np.ndarray | None = None
        self.reference_residual = 0.0
        self.reference_scale = 1.0
        self.reference_query_share: np.ndarray | None = None
        self.vector_norm = np.zeros(self.max_points, dtype=np.float32)
        self.total_updates = 0

    # ------------------------------------------------------------------
    # Construction and assignment
    # ------------------------------------------------------------------
    def _train_kmeans(
        self,
        vectors: np.ndarray,
        k: int,
        *,
        iters: int = 20,
        init: np.ndarray | None = None,
    ) -> np.ndarray:
        vectors = np.ascontiguousarray(vectors, dtype=np.float32)
        if len(vectors) == 0 or k <= 0:
            raise ValueError("empty training set or invalid k")
        k = min(int(k), len(vectors))
        if init is not None and len(init) == k:
            centers = np.ascontiguousarray(init, dtype=np.float32).copy()
            for _ in range(max(1, iters)):
                labels = self._assign_with(vectors, centers)
                new_centers = centers.copy()
                for cluster in range(k):
                    members = vectors[labels == cluster]
                    if len(members):
                        new_centers[cluster] = members.mean(axis=0)
                if np.allclose(new_centers, centers, atol=1e-5, rtol=1e-4):
                    centers = new_centers
                    break
                centers = new_centers
            return centers

        kmeans = faiss.Kmeans(
            self.dim,
            k,
            niter=max(5, int(iters)),
            nredo=1,
            verbose=False,
            seed=self.seed,
            min_points_per_centroid=1,
            max_points_per_centroid=10_000_000,
        )
        kmeans.train(vectors)
        return np.ascontiguousarray(kmeans.centroids, dtype=np.float32)

    @staticmethod
    def _assign_with(vectors: np.ndarray, centers: np.ndarray) -> np.ndarray:
        vectors = np.ascontiguousarray(vectors, dtype=np.float32)
        centers = np.ascontiguousarray(centers, dtype=np.float32)
        out = np.empty(len(vectors), dtype=np.int32)
        center_norm = np.einsum("ij,ij->i", centers, centers)
        block = 32_768
        for start in range(0, len(vectors), block):
            stop = min(start + block, len(vectors))
            x = vectors[start:stop]
            x_norm = np.einsum("ij,ij->i", x, x)[:, None]
            distance = x_norm + center_norm[None, :] - 2.0 * (x @ centers.T)
            out[start:stop] = np.argmin(distance, axis=1)
        return out

    def assign(self, vectors: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        active_ids = np.flatnonzero(self.active)
        labels_active, dist = self._assign_active(vectors, active_ids)
        return active_ids[labels_active], dist

    def _assign_active(
        self, vectors: np.ndarray, active_ids: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        vectors = np.ascontiguousarray(vectors, dtype=np.float32)
        centers = self.centroids[active_ids]
        out = np.empty(len(vectors), dtype=np.int32)
        dist_out = np.empty(len(vectors), dtype=np.float32)
        center_norm = np.einsum("ij,ij->i", centers, centers)
        block = 32_768
        for start in range(0, len(vectors), block):
            stop = min(start + block, len(vectors))
            x = vectors[start:stop]
            x_norm = np.einsum("ij,ij->i", x, x)[:, None]
            distance = x_norm + center_norm[None, :] - 2.0 * (x @ centers.T)
            label = np.argmin(distance, axis=1)
            out[start:stop] = label
            dist_out[start:stop] = np.maximum(
                0.0, distance[np.arange(stop - start), label]
            )
        return out, dist_out

    def build(
        self,
        vectors: np.ndarray,
        ids: np.ndarray,
        *,
        iters: int = 20,
    ) -> float:
        start = process_time_ns()
        vectors = np.ascontiguousarray(vectors, dtype=np.float32)
        ids = np.asarray(ids, dtype=np.int64)
        if len(vectors) != len(ids):
            raise ValueError("vector/id length mismatch")
        if len(vectors) > self.max_points:
            raise ValueError("initial set exceeds capacity")
        centers = self._train_kmeans(vectors, self.base_nlist, iters=iters)
        self._load_initial(vectors, ids, centers)
        return (process_time_ns() - start) / 1e9

    def _load_initial(
        self, vectors: np.ndarray, ids: np.ndarray, centers: np.ndarray
    ) -> None:
        self.n = len(vectors)
        self.live_count = len(vectors)
        self.vectors[: self.n] = vectors
        self.ids[: self.n] = ids
        self.alive[: self.n] = True
        self.assignment[: self.n] = -1
        self.vector_norm[: self.n] = np.einsum("ij,ij->i", vectors, vectors)
        self.pos_by_id = {int(id_): row for row, id_ in enumerate(ids)}
        if len(self.pos_by_id) != len(ids):
            raise ValueError("duplicate initial ID")

        self.active[:] = False
        self.centroids[:] = 0.0
        self.centroid_norm[:] = 0.0
        k = len(centers)
        self.active[:k] = True
        self.centroids[:k] = centers
        self.centroid_norm[:k] = np.einsum("ij,ij->i", centers, centers)
        for list_id in range(self.max_nlist):
            self.lists[list_id] = np.empty(0, dtype=np.int64)
        self.counts[:] = 0
        self.sums[:] = 0.0
        self.residual_sums[:] = 0.0
        self.max_radius[:] = 0.0
        self.prune_radius[:] = 0.0
        self.query_hits_window[:] = 0
        self.query_hits_prev[:] = 0
        self.update_hits_window[:] = 0
        self.delete_hits_window[:] = 0
        self.query_temperature[:] = 0.0
        self.total_updates = 0

        labels, dist = self._assign_active(vectors, np.arange(k))
        self.residuals[: self.n] = dist
        for row, label in enumerate(labels):
            list_id = int(label)
            self.lists[list_id] = np.append(self.lists[list_id], row)
            self.assignment[row] = list_id
            self.counts[list_id] += 1
            self.sums[list_id] += vectors[row]
            self.residual_sums[list_id] += float(dist[row])
        self._refresh_centroid_norms()
        self._refresh_all_radii()
        self.reference_centroids = self.centroids[:k].copy()
        self.reference_residual = float(
            np.average(dist, weights=np.ones_like(dist))
        )
        self.reference_scale = max(
            float(np.mean(self.centroid_norm[self.active]) ** 0.5), 1e-6
        )

    def _active_ids(self) -> np.ndarray:
        return np.flatnonzero(self.active)

    def _refresh_centroid_norms(self) -> None:
        self.centroid_norm[:] = np.einsum("ij,ij->i", self.centroids, self.centroids)

    def _refresh_list_radius(self, list_id: int) -> None:
        positions = self.lists[list_id]
        if len(positions):
            positions = positions[self.alive[positions]]
        if len(positions) == 0:
            self.max_radius[list_id] = 0.0
            self.prune_radius[list_id] = 0.0
            return
        residuals = self.residuals[positions]
        self.max_radius[list_id] = float(np.sqrt(np.max(residuals)))
        self.prune_radius[list_id] = float(
            np.sqrt(np.quantile(residuals, self.prune_quantile))
        )

    def _refresh_all_radii(self) -> None:
        self.max_radius[:] = 0.0
        self.prune_radius[:] = 0.0
        for list_id in self._active_ids():
            self._refresh_list_radius(int(list_id))

    def set_prune_quantile(self, quantile: float) -> None:
        self.prune_quantile = float(min(1.0, max(0.0, quantile)))
        self._refresh_all_radii()

    def reset_update_stats(self) -> None:
        self.update_hits_window[:] = 0
        self.delete_hits_window[:] = 0

    # ------------------------------------------------------------------
    # Updates
    # ------------------------------------------------------------------
    def insert(self, vectors: np.ndarray, ids: np.ndarray) -> tuple[float, int]:
        start = process_time_ns()
        vectors = np.ascontiguousarray(vectors, dtype=np.float32)
        ids = np.asarray(ids, dtype=np.int64)
        if len(vectors) != len(ids):
            raise ValueError("vector/id length mismatch")
        if self.n + len(vectors) > self.max_points:
            raise ValueError("index capacity exceeded")
        if len(set(map(int, ids.tolist())) & self.pos_by_id.keys()):
            raise ValueError("duplicate live insert ID")
        active_ids = self._active_ids()
        labels, dist = self._assign_active(vectors, active_ids)
        positions = np.arange(self.n, self.n + len(vectors), dtype=np.int64)
        list_ids = active_ids[labels]
        self.vectors[positions] = vectors
        self.ids[positions] = ids
        self.alive[positions] = True
        self.vector_norm[positions] = np.einsum("ij,ij->i", vectors, vectors)
        self.residuals[positions] = dist
        for row, list_id, distance in zip(positions, list_ids, dist):
            list_id = int(list_id)
            self.lists[list_id] = np.append(self.lists[list_id], int(row))
            self.assignment[row] = list_id
            self.update_hits_window[list_id] += 1
            self.counts[list_id] += 1
            self.sums[list_id] += vectors[row - positions[0]]
            self.residual_sums[list_id] += float(distance)
            self.max_radius[list_id] = max(
                self.max_radius[list_id], float(np.sqrt(distance))
            )
            self.prune_radius[list_id] = max(
                self.prune_radius[list_id], float(np.sqrt(distance))
            )
            self.pos_by_id[int(self.ids[row])] = int(row)
        self.n += len(vectors)
        self.live_count += len(vectors)
        self.total_updates += len(vectors)
        return (process_time_ns() - start) / 1e9, len(vectors)

    def remove(self, ids: np.ndarray) -> tuple[float, int]:
        start = process_time_ns()
        removed = 0
        for id_ in np.asarray(ids, dtype=np.int64):
            position = self.pos_by_id.pop(int(id_), None)
            if position is None or not self.alive[position]:
                raise KeyError(f"unknown live ID {int(id_)}")
            self.alive[position] = False
            listed = int(self.assignment[position])
            if listed < 0:
                raise RuntimeError("live vector absent from every inverted list")
            self.counts[listed] -= 1
            self.sums[listed] -= self.vectors[position]
            self.residual_sums[listed] -= float(self.residuals[position])
            self.delete_hits_window[listed] += 1
            removed += 1
        self.live_count -= removed
        self.total_updates += removed
        return (process_time_ns() - start) / 1e9, removed

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def query(
        self,
        queries: np.ndarray,
        nprobe: int,
        *,
        k: int = 10,
        warmup: int = 3,
        adaptive_prune: bool = False,
    ) -> QueryResult:
        queries = np.ascontiguousarray(queries, dtype=np.float32)
        active_ids = self._active_ids()
        if len(active_ids) == 0:
            raise RuntimeError("empty active index")
        nprobe = min(max(1, int(nprobe)), len(active_ids))
        centers = self.centroids[active_ids]
        center_norm = self.centroid_norm[active_ids]
        ids_out = np.full((len(queries), k), -1, dtype=np.int64)
        dist_out = np.full((len(queries), k), np.inf, dtype=np.float32)
        latency = np.zeros(len(queries), dtype=np.float64)
        scanned = np.zeros(len(queries), dtype=np.int32)
        candidates = np.zeros(len(queries), dtype=np.int32)
        self.query_hits_prev = self.query_hits_window.copy()
        self.query_hits_window[:] = 0

        for row, query in enumerate(queries):
            start = perf_counter_ns()
            q_norm = float(query @ query)
            centroid_distance = q_norm + center_norm - 2.0 * (centers @ query)
            if nprobe == len(active_ids):
                selected_active = np.arange(len(active_ids))
            else:
                selected_active = np.argpartition(centroid_distance, nprobe - 1)[:nprobe]
            selected_active = selected_active[
                np.argsort(centroid_distance[selected_active], kind="stable")
            ]
            selected_lists = active_ids[selected_active]
            best_pos = np.empty(k, dtype=np.int64)
            best_dist = np.full(k, np.inf, dtype=np.float32)
            filled = 0
            n_candidates = 0
            scan_count = 0
            scanned_list_ids: list[int] = []
            for list_index, list_id in enumerate(selected_lists):
                if (
                    adaptive_prune
                    and filled >= k
                    and list_index + 1 < len(selected_lists)
                ):
                    next_active = int(selected_active[list_index + 1])
                    next_list = int(active_ids[next_active])
                    centroid_lower = max(
                        0.0,
                        float(np.sqrt(max(centroid_distance[next_active], 0.0)))
                        - float(self.prune_radius[next_list]),
                    )
                    if centroid_lower * centroid_lower > float(best_dist[k - 1]) * 1.000001:
                        break
                scan_count += 1
                scanned_list_ids.append(int(list_id))
                positions = self.lists[int(list_id)]
                if len(positions) == 0:
                    continue
                positions = positions[self.alive[positions]]
                if len(positions) == 0:
                    continue
                data = self.vectors[positions]
                distance = (
                    q_norm
                    + self.vector_norm[positions]
                    - 2.0 * (data @ query)
                )
                n_candidates += len(distance)
                take = min(k, len(distance))
                local = np.argpartition(distance, take - 1)[:take]
                merged_pos = np.concatenate([best_pos[:filled], positions[local]])
                merged_dist = np.concatenate([best_dist[:filled], distance[local]])
                take_merged = min(k, len(merged_dist))
                keep = np.argpartition(merged_dist, take_merged - 1)[:take_merged]
                order = np.argsort(merged_dist[keep], kind="stable")
                keep = keep[order]
                best_pos[:take_merged] = merged_pos[keep]
                best_dist[:take_merged] = merged_dist[keep]
                filled = take_merged
            order = np.argsort(best_dist[:filled], kind="stable")
            selected_positions = best_pos[:filled][order]
            ids_out[row, :filled] = self.ids[selected_positions]
            dist_out[row, :filled] = np.maximum(0.0, best_dist[:filled][order])
            latency[row] = (perf_counter_ns() - start) / 1e6
            scanned[row] = scan_count
            candidates[row] = n_candidates
            self.query_hits_window[scanned_list_ids] += 1

        if warmup > 0 and len(latency) <= 1:
            pass
        alpha = 0.25
        self.query_temperature *= 1.0 - alpha
        if self.query_hits_window.sum() > 0:
            share = self.query_hits_window / self.query_hits_window.sum()
            self.query_temperature += alpha * share
        return QueryResult(
            ids=ids_out,
            distances=dist_out,
            latency_ms=latency,
            lists_scanned=scanned,
            candidates=candidates,
        )

    @staticmethod
    def _cap_volume_fraction(ratio: np.ndarray, dim: int) -> np.ndarray:
        ratio = np.clip(np.asarray(ratio, dtype=np.float64), 0.0, 1.0)
        out = 0.5 * betainc(
            (dim + 1.0) / 2.0,
            0.5,
            np.maximum(0.0, 1.0 - ratio * ratio),
        )
        return np.asarray(out, dtype=np.float64)

    def query_geometric_aps(
        self,
        queries: np.ndarray,
        max_probe: int,
        *,
        target_recall: float = 0.90,
        k: int = 10,
        min_probe: int = 1,
        radius_recompute: float = 0.01,
    ) -> QueryResult:
        """Quake-style geometric APS on the base IVF level.

        The query hypersphere is centred at q with radius equal to the current
        k-th distance. A candidate partition is approximated by the half-space
        on its side of the perpendicular bisector between the nearest centroid
        and its own centroid. The hyperspherical cap fraction is computed with
        the regularized incomplete beta function, matching the model described
        in Quake Section 5. Probabilities are renormalized and recomputed when
        the query radius shrinks by more than `radius_recompute`.
        """
        queries = np.ascontiguousarray(queries, dtype=np.float32)
        active_ids = self._active_ids()
        if len(active_ids) == 0:
            raise RuntimeError("empty active index")
        max_probe = min(max(1, int(max_probe)), len(active_ids))
        min_probe = min(max(1, int(min_probe)), max_probe)
        centers = self.centroids[active_ids]
        center_norm = self.centroid_norm[active_ids]
        ids_out = np.full((len(queries), k), -1, dtype=np.int64)
        dist_out = np.full((len(queries), k), np.inf, dtype=np.float32)
        latency = np.zeros(len(queries), dtype=np.float64)
        scanned = np.zeros(len(queries), dtype=np.int32)
        candidates_out = np.zeros(len(queries), dtype=np.int32)
        self.query_hits_prev = self.query_hits_window.copy()
        self.query_hits_window[:] = 0

        for row, query in enumerate(queries):
            start = perf_counter_ns()
            q_norm = float(query @ query)
            centroid_distance = q_norm + center_norm - 2.0 * (centers @ query)
            order = np.argsort(centroid_distance, kind="stable")[:max_probe]
            selected_lists = active_ids[order]
            best_pos = np.empty(k, dtype=np.int64)
            best_dist = np.full(k, np.inf, dtype=np.float32)
            filled = 0
            n_candidates = 0
            scanned_list_ids: list[int] = []
            scanned_flags = np.zeros(len(order), dtype=bool)
            cumulative = 0.0
            probabilities = np.zeros(len(order), dtype=np.float64)
            rho = np.inf

            def scan_index(position: int) -> None:
                nonlocal filled, n_candidates, rho
                list_id = int(selected_lists[position])
                if scanned_flags[position]:
                    return
                scanned_flags[position] = True
                scanned_list_ids.append(list_id)
                positions = self.lists[list_id]
                if len(positions) == 0:
                    return
                positions = positions[self.alive[positions]]
                if len(positions) == 0:
                    return
                data = self.vectors[positions]
                distance = (
                    q_norm
                    + self.vector_norm[positions]
                    - 2.0 * (data @ query)
                )
                n_candidates += len(distance)
                take = min(k, len(distance))
                local = np.argpartition(distance, take - 1)[:take]
                merged_pos = np.concatenate([best_pos[:filled], positions[local]])
                merged_dist = np.concatenate([best_dist[:filled], distance[local]])
                take_merged = min(k, len(merged_dist))
                keep = np.argpartition(merged_dist, take_merged - 1)[:take_merged]
                keep = keep[np.argsort(merged_dist[keep], kind="stable")]
                best_pos[:take_merged] = merged_pos[keep]
                best_dist[:take_merged] = merged_dist[keep]
                filled = take_merged
                if filled >= k:
                    rho = float(np.sqrt(max(best_dist[k - 1], 0.0)))

            def recompute_probabilities() -> None:
                nonlocal cumulative
                c0 = centers[order[0]]
                remaining = np.flatnonzero(~scanned_flags)
                if len(remaining) == 0:
                    cumulative = 1.0
                    return
                delta = centers[order[remaining]] - c0
                norms = np.linalg.norm(delta, axis=1)
                valid = norms > 1e-12
                h = np.zeros(len(remaining), dtype=np.float64)
                if np.any(valid):
                    unit = delta[valid] / norms[valid, None]
                    mid = 0.5 * (centers[order[remaining[valid]]] + c0)
                    h[valid] = np.einsum("ij,ij->i", mid - query, unit)
                if not np.isfinite(rho) or rho <= 1e-12:
                    fractions = np.ones(len(remaining), dtype=np.float64)
                else:
                    fractions = self._cap_volume_fraction(h / rho, self.dim)
                total = float(fractions.sum())
                if total <= 1e-15:
                    fractions[:] = 1.0 / len(fractions)
                else:
                    fractions /= total
                p0 = float(np.prod(np.maximum(0.0, 1.0 - fractions)))
                probabilities[:] = 0.0
                probabilities[remaining] = (1.0 - p0) * fractions
                cumulative = p0 + float(probabilities[scanned_flags].sum())

            scan_index(0)
            if min_probe > 1:
                for position in range(1, min_probe):
                    scan_index(position)
            old_rho = rho
            recompute_probabilities()
            while cumulative < target_recall and np.any(~scanned_flags):
                remaining = np.flatnonzero(~scanned_flags)
                next_position = int(remaining[np.argmax(probabilities[remaining])])
                scan_index(next_position)
                if filled < k:
                    continue
                if abs(rho - old_rho) > radius_recompute * max(old_rho, 1e-12):
                    old_rho = rho
                    recompute_probabilities()
                else:
                    cumulative += float(probabilities[next_position])
            sort_order = np.argsort(best_dist[:filled], kind="stable")
            selected_positions = best_pos[:filled][sort_order]
            ids_out[row, :filled] = self.ids[selected_positions]
            dist_out[row, :filled] = np.maximum(0.0, best_dist[:filled][sort_order])
            latency[row] = (perf_counter_ns() - start) / 1e6
            scanned[row] = len(scanned_list_ids)
            candidates_out[row] = n_candidates
            self.query_hits_window[scanned_list_ids] += 1

        alpha = 0.25
        self.query_temperature *= 1.0 - alpha
        if self.query_hits_window.sum() > 0:
            share = self.query_hits_window / self.query_hits_window.sum()
            self.query_temperature += alpha * share
        return QueryResult(
            ids=ids_out,
            distances=dist_out,
            latency_ms=latency,
            lists_scanned=scanned,
            candidates=candidates_out,
        )

    def query_grouped(
        self,
        queries: np.ndarray,
        nprobe: int,
        *,
        k: int = 10,
    ) -> GroupedQueryResult:
        """Scan each inverted list once for all queries that request it.

        This is the multi-query execution idea used by Quake: instead of
        scanning a list independently per query, group queries by partition and
        reuse one distance matrix per partition.
        """
        queries = np.ascontiguousarray(queries, dtype=np.float32)
        active_ids = self._active_ids()
        if len(active_ids) == 0:
            raise RuntimeError("empty active index")
        nprobe = min(max(1, int(nprobe)), len(active_ids))
        start_wall = perf_counter_ns()
        start_cpu = process_time_ns()
        q_norm = np.einsum("ij,ij->i", queries, queries)
        centers = self.centroids[active_ids]
        center_norm = self.centroid_norm[active_ids]
        centroid_distance = (
            q_norm[:, None]
            + center_norm[None, :]
            - 2.0 * (queries @ centers.T)
        )
        if nprobe == len(active_ids):
            selected = np.argsort(centroid_distance, axis=1, kind="stable")
        else:
            selected = np.argpartition(
                centroid_distance, nprobe - 1, axis=1
            )[:, :nprobe]
            order = np.argsort(
                np.take_along_axis(centroid_distance, selected, axis=1),
                axis=1,
                kind="stable",
            )
            selected = np.take_along_axis(selected, order, axis=1)

        best_pos = np.full((len(queries), k), -1, dtype=np.int64)
        best_dist = np.full((len(queries), k), np.inf, dtype=np.float32)
        filled = np.zeros(len(queries), dtype=np.int32)
        list_queries: list[list[int]] = [[] for _ in range(len(active_ids))]
        for query_index, row in enumerate(selected):
            for active_position in row:
                list_queries[int(active_position)].append(query_index)
        candidates = 0
        scanned_lists = 0
        for active_position, query_indices in enumerate(list_queries):
            if not query_indices:
                continue
            scanned_lists += 1
            list_id = int(active_ids[active_position])
            positions = self.lists[list_id]
            if len(positions) == 0:
                continue
            positions = positions[self.alive[positions]]
            if len(positions) == 0:
                continue
            q_idx = np.asarray(query_indices, dtype=np.int64)
            data = self.vectors[positions]
            query_block = queries[q_idx]
            distance = (
                q_norm[q_idx, None]
                + self.vector_norm[positions][None, :]
                - 2.0 * (query_block @ data.T)
            )
            candidates += int(distance.size)
            take = min(k, distance.shape[1])
            local_top = np.argpartition(distance, take - 1, axis=1)[:, :take]
            local_dist = np.take_along_axis(distance, local_top, axis=1)
            local_pos = positions[local_top]
            # Merge the list-local top-k into the running per-query top-k in
            # one vectorised step.  The earlier row-at-a-time Python merge was
            # most of scan time on a fine-grained index because it performed a
            # small argpartition and several copies for every list-query pair.
            merged_dist = np.concatenate(
                [best_dist[q_idx], local_dist], axis=1
            )
            merged_pos = np.concatenate([best_pos[q_idx], local_pos], axis=1)
            if merged_dist.shape[1] > k:
                keep = np.argpartition(merged_dist, k - 1, axis=1)[:, :k]
                merged_dist = np.take_along_axis(merged_dist, keep, axis=1)
                merged_pos = np.take_along_axis(merged_pos, keep, axis=1)
            order = np.argsort(merged_dist, axis=1, kind="stable")
            merged_dist = np.take_along_axis(merged_dist, order, axis=1)
            merged_pos = np.take_along_axis(merged_pos, order, axis=1)
            best_dist[q_idx] = merged_dist
            best_pos[q_idx] = merged_pos
            filled[q_idx] = np.minimum(k, filled[q_idx] + take)
        ids_out = np.full((len(queries), k), -1, dtype=np.int64)
        dist_out = np.full((len(queries), k), np.inf, dtype=np.float32)
        for query_index in range(len(queries)):
            count = int(filled[query_index])
            order = np.argsort(best_dist[query_index, :count], kind="stable")
            positions = best_pos[query_index, :count][order]
            ids_out[query_index, :count] = self.ids[positions]
            dist_out[query_index, :count] = np.maximum(
                0.0, best_dist[query_index, :count][order]
            )
        return GroupedQueryResult(
            ids=ids_out,
            distances=dist_out,
            cpu_s=(process_time_ns() - start_cpu) / 1e9,
            wall_ms=(perf_counter_ns() - start_wall) / 1e6,
            lists_scanned_mean=scanned_lists / max(1, len(queries)),
            candidates_mean=candidates / max(1, len(queries)),
        )

    # ------------------------------------------------------------------
    # State and monitor
    # ------------------------------------------------------------------
    def state(
        self,
        *,
        update_count: int = 0,
    ) -> tuple[IndexState, float]:
        start = process_time_ns()
        active_ids = self._active_ids()
        sizes = self.counts[active_ids].astype(np.float64)
        positive = sizes[sizes > 0]
        mean_size = float(positive.mean()) if len(positive) else 0.0
        median_size = float(np.median(positive)) if len(positive) else 1.0
        size_cv = float(positive.std() / max(mean_size, 1e-12)) if len(positive) else 0.0
        size_max_ratio = float(positive.max() / max(median_size, 1e-12)) if len(positive) else 0.0

        centroid_means = np.divide(
            self.sums[active_ids],
            sizes[:, None],
            out=np.zeros_like(self.sums[active_ids]),
            where=sizes[:, None] > 0,
        )
        residual_mean = np.divide(
            self.residual_sums[active_ids],
            sizes,
            out=np.zeros_like(sizes),
            where=sizes > 0,
        )
        live_weights = sizes / max(float(sizes.sum()), 1.0)
        residual = float(live_weights @ residual_mean)
        residual_ratio = residual / max(self.reference_residual, 1e-12)

        if self.reference_centroids is not None:
            reference = self.reference_centroids
            common = min(len(reference), len(active_ids))
            drift = np.linalg.norm(
                centroid_means[:common] - reference[:common], axis=1
            ) / max(self.reference_scale, 1e-12)
            if len(drift):
                centroid_drift_mean = float(drift.mean())
                centroid_drift_p95 = float(np.percentile(drift, 95))
            else:
                centroid_drift_mean = centroid_drift_p95 = 0.0
        else:
            centroid_drift_mean = centroid_drift_p95 = 0.0

        hits = self.query_hits_prev[active_ids].astype(np.float64)
        if hits.sum() > 0:
            share = hits / hits.sum()
            entropy = float(-(share[share > 0] * np.log(share[share > 0])).sum())
            hhi = float((share**2).sum())
            if self.reference_query_share is None:
                self.reference_query_share = share.copy()
                query_shift = 0.0
            else:
                reference = self.reference_query_share
                common = min(len(reference), len(share))
                query_shift = float(
                    0.5 * np.abs(share[:common] - reference[:common]).sum()
                )
        else:
            share = np.zeros(len(active_ids), dtype=np.float64)
            entropy = hhi = query_shift = 0.0

        normalized_hits = share / max(float(share.max()), 1e-12) if len(share) else share
        update_counts = (
            self.update_hits_window[active_ids]
            + self.delete_hits_window[active_ids]
        ).astype(np.float64)
        if update_counts.sum() > 0:
            update_share = update_counts / update_counts.sum()
            top = min(8, len(update_share))
            update_topk_share = float(
                np.sort(update_share)[-top:].sum()
            )
            update_hhi = float((update_share**2).sum())
        else:
            update_topk_share = update_hhi = 0.0
        size_excess = np.maximum(0.0, sizes / max(median_size, 1e-12) - 1.0)
        residual_excess = np.maximum(
            0.0, residual_mean / max(self.reference_residual, 1e-12) - 1.0
        )
        if self.reference_centroids is not None:
            common = min(len(self.reference_centroids), len(centroid_means))
            drift_all = np.zeros(len(active_ids), dtype=np.float64)
            drift_all[:common] = (
                np.linalg.norm(
                    centroid_means[:common] - self.reference_centroids[:common],
                    axis=1,
                )
                / max(self.reference_scale, 1e-12)
            )
        else:
            drift_all = np.zeros(len(active_ids), dtype=np.float64)
        scores = normalized_hits * (
            0.45 * size_excess + 0.35 * drift_all + 0.20 * residual_excess
        )
        cpu = (process_time_ns() - start) / 1e9
        return (
            IndexState(
                nlist=len(active_ids),
                live_size=self.live_count,
                size_cv=size_cv,
                size_max_ratio=size_max_ratio,
                residual_mean=residual,
                residual_ratio=residual_ratio,
                centroid_drift_mean=centroid_drift_mean,
                centroid_drift_p95=centroid_drift_p95,
                query_shift=query_shift,
                query_entropy=entropy,
                access_hhi=hhi,
                update_topk_share=update_topk_share,
                update_hhi=update_hhi,
                update_fraction=update_count / max(self.live_count, 1),
                list_sizes=sizes,
                list_scores=scores,
            ),
            cpu,
        )

    # ------------------------------------------------------------------
    # Local primitives
    # ------------------------------------------------------------------
    def _purge_list(self, list_id: int) -> None:
        values = self.lists[list_id]
        if len(values):
            self.lists[list_id] = values[self.alive[values]]

    def _allocate_lists(self, count: int) -> list[int]:
        free = [int(i) for i in np.flatnonzero(~self.active)]
        if len(free) < count:
            raise RuntimeError("centroid capacity exhausted")
        chosen = free[:count]
        for list_id in chosen:
            self.active[list_id] = True
            self.lists[list_id] = np.empty(0, dtype=np.int64)
        return chosen

    def _replace_lists(
        self,
        old_ids: list[int],
        positions: np.ndarray,
        centers: np.ndarray,
        *,
        iters: int = 10,
        k_new: int | None = None,
        preserve_centroids: bool = False,
    ) -> tuple[int, int, int]:
        old_ids = [int(x) for x in old_ids]
        if not old_ids:
            return 0, 0, 0
        k_new = int(k_new or len(old_ids))
        if k_new <= 0:
            raise ValueError("invalid k_new")
        positions = np.asarray(positions, dtype=np.int64)
        positions = positions[self.alive[positions]]
        if len(positions) < max(2, k_new):
            return 0, 0, 0
        vectors = self.vectors[positions]
        if preserve_centroids and len(centers) == k_new:
            trained = self._train_kmeans(
                vectors, k_new, iters=iters, init=centers[:k_new]
            )
        else:
            trained = self._train_kmeans(vectors, k_new, iters=iters)
        labels = self._assign_with(vectors, trained)
        dist = (
            np.einsum("ij,ij->i", vectors, vectors)
            + np.einsum("ij,ij->i", trained, trained)[labels]
            - 2.0 * np.einsum("ij,ij->i", vectors, trained[labels])
        )
        dist = np.maximum(dist, 0.0).astype(np.float32)

        old_set = set(old_ids)
        for list_id in old_ids:
            values = self.lists[list_id]
            if len(values):
                keep = ~np.isin(values, positions)
                self.lists[list_id] = values[keep]
            self.counts[list_id] = 0
            self.sums[list_id] = 0.0
            self.residual_sums[list_id] = 0.0
        # Positions from old lists are always in `positions`, so their lists
        # are now empty; clear stale tombstones as well.
        for list_id in old_ids:
            self._purge_list(list_id)

        if k_new <= len(old_ids):
            new_ids = old_ids[:k_new]
            for list_id in old_ids[k_new:]:
                self.active[list_id] = False
                self.counts[list_id] = 0
                self.sums[list_id] = 0.0
                self.residual_sums[list_id] = 0.0
        else:
            extra = k_new - len(old_ids)
            new_ids = old_ids + self._allocate_lists(extra)

        for list_id, center in zip(new_ids, trained):
            self.centroids[list_id] = center
            self.active[list_id] = True
            self.lists[list_id] = np.empty(0, dtype=np.int64)
            self.counts[list_id] = 0
            self.sums[list_id] = 0.0
            self.residual_sums[list_id] = 0.0
        for row, label, distance in zip(positions, labels, dist):
            list_id = new_ids[int(label)]
            self.lists[list_id] = np.append(self.lists[list_id], int(row))
            self.assignment[row] = list_id
            self.counts[list_id] += 1
            self.sums[list_id] += self.vectors[row]
            self.residual_sums[list_id] += float(distance)
            self.residuals[row] = distance
        self._refresh_centroid_norms()
        for list_id in range(self.max_nlist):
            self._refresh_list_radius(list_id)
        return len(new_ids), len(positions), len(trained)

    def _neighbor_lists(self, list_ids: list[int], count: int) -> list[int]:
        active = self._active_ids()
        active = active[~np.isin(active, list_ids)]
        if len(active) == 0:
            return []
        centers = self.centroids[list_ids]
        distance = -2.0 * (centers @ self.centroids[active].T)
        nearest = np.argsort(distance, axis=1, kind="stable")
        chosen: list[int] = []
        for row in range(len(list_ids)):
            for col in nearest[row]:
                candidate = int(active[col])
                if candidate not in chosen:
                    chosen.append(candidate)
                    break
            if len(chosen) >= count:
                break
        return chosen

    def local_reindex(
        self,
        list_ids: list[int],
        *,
        k_new: int | None = None,
        iters: int = 10,
    ) -> MaintenanceResult:
        start_wall = perf_counter_ns()
        start = process_time_ns()
        list_ids = sorted(set(map(int, list_ids)))
        if not list_ids:
            return MaintenanceResult("noop", 0.0, 0.0, len(self._active_ids()), len(self._active_ids()), 0, 0, 0, 0)
        before = len(self._active_ids())
        positions = np.unique(
            np.concatenate([self.lists[list_id] for list_id in list_ids])
        )
        positions = positions[self.alive[positions]]
        centers = self.centroids[list_ids]
        created, moved, clusters = self._replace_lists(
            list_ids,
            positions,
            centers,
            iters=iters,
            k_new=k_new if k_new is not None else len(list_ids),
        )
        after = len(self._active_ids())
        cpu = (process_time_ns() - start) / 1e9
        wall = (perf_counter_ns() - start_wall) / 1e6
        return MaintenanceResult(
            action="local_reindex",
            cpu_s=cpu,
            wall_ms=wall,
            lists_before=before,
            lists_after=after,
            lists_modified=len(list_ids),
            vectors_moved=moved,
            clusters_created=max(0, created - len(list_ids)),
            clusters_removed=max(0, len(list_ids) - created),
        )

    def full_rebuild(self, *, iters: int = 15) -> MaintenanceResult:
        start_wall = perf_counter_ns()
        start_cpu = process_time_ns()
        before = len(self._active_ids())
        positions = np.flatnonzero(self.alive)
        vectors = self.vectors[positions]
        ids = self.ids[positions]
        centers = self._train_kmeans(vectors, self.base_nlist, iters=iters)

        self.active[:] = False
        self.centroids[:] = 0.0
        self.centroid_norm[:] = 0.0
        for list_id in range(self.max_nlist):
            self.lists[list_id] = np.empty(0, dtype=np.int64)
        self.counts[:] = 0
        self.sums[:] = 0.0
        self.residual_sums[:] = 0.0
        k = len(centers)
        self.active[:k] = True
        self.centroids[:k] = centers
        labels, dist = self._assign_active(vectors, np.arange(k))
        for row, label, distance in zip(positions, labels, dist):
            list_id = int(label)
            self.lists[list_id] = np.append(self.lists[list_id], int(row))
            self.assignment[row] = list_id
            self.counts[list_id] += 1
            self.sums[list_id] += self.vectors[row]
            self.residual_sums[list_id] += float(distance)
            self.residuals[row] = distance
        self._refresh_centroid_norms()
        for list_id in range(self.max_nlist):
            self._refresh_list_radius(list_id)
        cpu = (process_time_ns() - start_cpu) / 1e9
        wall = (perf_counter_ns() - start_wall) / 1e6
        return MaintenanceResult(
            action="full_rebuild",
            cpu_s=cpu,
            wall_ms=wall,
            lists_before=before,
            lists_after=k,
            lists_modified=before,
            vectors_moved=len(positions),
            clusters_created=max(0, k - before),
            clusters_removed=max(0, before - k),
            global_rebuild=True,
        )

    # ------------------------------------------------------------------
    # Paper-inspired maintenance policies
    # ------------------------------------------------------------------
    def dedrift_split(
        self,
        *,
        largest: int = 8,
        iters: int = 8,
        max_actions: int = 1,
    ) -> MaintenanceResult:
        """DeDrift-Split (paper-reproduced; Section 5.1).

        The paper gathers the k largest lists, trains k2 clusters so that the
        average cluster size approaches the median, and removes the k2-k
        smallest lists. We keep K fixed by selecting exactly k2 lists.
        """
        start = process_time_ns()
        active = self._active_ids()
        sizes = self.counts[active]
        live = sizes > 0
        active = active[live]
        sizes = sizes[live]
        if len(active) < largest + 2:
            return MaintenanceResult("dedrift_skip", 0.0, 0.0, len(active), len(active), 0, 0, 0, 0)
        median = max(float(np.median(sizes)), 1.0)
        order = np.argsort(-sizes, kind="stable")
        chosen_large = list(map(int, active[order[:largest]]))
        batch_size = float(sizes[order[:largest]].sum())
        k2 = int(np.ceil(batch_size / median))
        k2 = max(largest, min(k2, len(active) - 1))
        small_order = np.argsort(sizes, kind="stable")
        chosen_small = [
            int(x)
            for x in active[small_order]
            if int(x) not in chosen_large
        ][: max(0, k2 - largest)]
        selected = sorted(set(chosen_large + chosen_small))
        positions = np.unique(
            np.concatenate([self.lists[list_id] for list_id in selected])
        )
        positions = positions[self.alive[positions]]
        centers = self.centroids[selected]
        before = len(self._active_ids())
        created, moved, clusters = self._replace_lists(
            selected,
            positions,
            centers,
            iters=iters,
            k_new=len(selected),
        )
        after = len(self._active_ids())
        return MaintenanceResult(
            action="dedrift_split",
            cpu_s=(process_time_ns() - start) / 1e9,
            wall_ms=0.0,
            lists_before=before,
            lists_after=after,
            lists_modified=len(selected),
            vectors_moved=moved,
            clusters_created=max(0, created - len(selected)),
            clusters_removed=max(0, len(selected) - created),
        )

    def lire(
        self,
        *,
        max_size: int = 3_000,
        min_size: int = 120,
        max_splits: int = 4,
        reassign_neighbors: int = 4,
        iters: int = 8,
    ) -> MaintenanceResult:
        """SPFresh/LIRE-style split, merge, and boundary reassignment."""
        start = process_time_ns()
        before = len(self._active_ids())
        moved = 0
        splits = merges = 0

        for _ in range(max_splits):
            active = self._active_ids()
            sizes = self.counts[active]
            order = np.argsort(-sizes, kind="stable")
            if not len(order) or sizes[order[0]] <= max_size:
                break
            target = int(active[order[0]])
            neighbors = self._neighbor_lists([target], reassign_neighbors)
            if not neighbors:
                break
            self.local_reindex([target], k_new=2, iters=iters)
            splits += 1
            # LIRE reassigns boundary vectors only. Search the split list's
            # nearest neighborhoods and move any vector whose nearest centroid
            # changed after the split.
            new_active = self._active_ids()
            new_centers = self.centroids[new_active]
            near = np.argsort(
                -2.0 * (new_centers @ self.centroids[target]), kind="stable"
            )[: reassign_neighbors + 2]
            probe_lists = [int(new_active[x]) for x in near]
            probe_lists += neighbors
            positions = np.unique(
                np.concatenate(
                    [self.lists[list_id] for list_id in sorted(set(probe_lists))]
                )
            )
            positions = positions[self.alive[positions]]
            if len(positions):
                vectors = self.vectors[positions]
                labels, dist = self._assign_active(vectors, new_active)
                changed = 0
                for position, list_id, distance in zip(positions, labels, dist):
                    old_list = self._list_of(int(position))
                    new_list = int(new_active[int(list_id)])
                    if old_list != new_list:
                        self._move_position(int(position), old_list, new_list, float(distance))
                        changed += 1
                moved += changed

        for _ in range(max_splits):
            active = self._active_ids()
            sizes = self.counts[active]
            small = np.flatnonzero(sizes < min_size)
            if len(small) < 1:
                break
            small_ids = active[small]
            # Merge the smallest list into its nearest surviving list. This
            # keeps K bounded even though LIRE permits split-driven growth.
            victim = int(small_ids[np.argmin(self.counts[small_ids])])
            neighbor = self._neighbor_lists([victim], 1)
            if not neighbor:
                break
            self.local_reindex([victim, neighbor[0]], k_new=1, iters=iters)
            merges += 1

        after = len(self._active_ids())
        return MaintenanceResult(
            action="lire",
            cpu_s=(process_time_ns() - start) / 1e9,
            wall_ms=0.0,
            lists_before=before,
            lists_after=after,
            lists_modified=splits * 2 + merges * 2,
            vectors_moved=moved,
            clusters_created=splits,
            clusters_removed=merges,
        )

    def _list_of(self, position: int) -> int:
        list_id = int(self.assignment[position])
        if list_id < 0 or not self.active[list_id]:
            raise RuntimeError("position not found in inverted lists")
        return list_id

    def _move_position(
        self, position: int, old_list: int, new_list: int, distance: float
    ) -> None:
        values = self.lists[old_list]
        where = np.flatnonzero(values == position)
        if len(where):
            self.lists[old_list] = np.delete(values, where[0])
        self.lists[new_list] = np.append(self.lists[new_list], position)
        self.counts[old_list] -= 1
        self.counts[new_list] += 1
        self.assignment[position] = new_list
        self.sums[old_list] -= self.vectors[position]
        self.sums[new_list] += self.vectors[position]
        self.residual_sums[old_list] -= float(self.residuals[position])
        self.residual_sums[new_list] += float(distance)
        self.residuals[position] = distance

    def ada_ivf(
        self,
        *,
        threshold: float = 0.55,
        beta: float = 0.5,
        neighbors: int = 4,
        max_actions: int = 2,
        global_size_cv: float = 0.75,
        global_residual_ratio: float = 1.35,
        iters: int = 8,
    ) -> MaintenanceResult:
        """Ada-IVF local indicator and reindexing (paper-reproduced)."""
        start = process_time_ns()
        active = self._active_ids()
        sizes = self.counts[active].astype(np.float64)
        if len(active) == 0:
            return MaintenanceResult("ada_skip", 0.0, 0.0, 0, 0, 0, 0, 0, 0)
        mean_size = max(float(sizes.mean()), 1.0)
        size_imbalance = np.maximum(0.0, np.abs(sizes - mean_size) / mean_size)
        if self.reference_centroids is not None:
            common = min(len(self.reference_centroids), len(active))
            drift = np.zeros(len(active), dtype=np.float64)
            means = np.divide(
                self.sums[active],
                sizes[:, None],
                out=np.zeros_like(self.sums[active]),
                where=sizes[:, None] > 0,
            )
            drift[:common] = np.linalg.norm(
                means[:common] - self.reference_centroids[:common], axis=1
            ) / max(self.reference_scale, 1e-12)
        else:
            drift = np.zeros(len(active), dtype=np.float64)
        temperature = self.query_temperature[active]
        if temperature.max() > 0:
            temperature = temperature / temperature.max()
        score = temperature * (beta * size_imbalance + (1.0 - beta) * drift)
        order = np.argsort(-score, kind="stable")

        size_cv = float(sizes.std() / max(sizes.mean(), 1e-12))
        residual_ratio = (
            float((self.residual_sums[active] / np.maximum(sizes, 1)).mean())
            / max(self.reference_residual, 1e-12)
        )
        global_trigger = size_cv > global_size_cv or residual_ratio > global_residual_ratio
        if global_trigger:
            return self.full_rebuild(iters=max(10, iters))

        modified = 0
        moved = 0
        for row in order:
            if score[row] < threshold or modified >= max_actions:
                break
            candidate = int(active[row])
            group = [candidate] + self._neighbor_lists([candidate], neighbors)
            result = self.local_reindex(group, k_new=len(group), iters=iters)
            modified += result.lists_modified
            moved += result.vectors_moved
        after = len(self._active_ids())
        return MaintenanceResult(
            action="ada_ivf",
            cpu_s=(process_time_ns() - start) / 1e9,
            wall_ms=0.0,
            lists_before=len(active),
            lists_after=after,
            lists_modified=modified,
            vectors_moved=moved,
            clusters_created=0,
            clusters_removed=0,
        )

    def quake_cost_maintenance(
        self,
        *,
        max_actions: int = 2,
        tau: float = 250e-6,
        alpha: float = 0.5,
        split_ratio: float = 1.25,
        iters: int = 8,
    ) -> MaintenanceResult:
        """Quake's cost-model split/merge (paper-reproduced, not official)."""
        start = process_time_ns()
        active = self._active_ids()
        sizes = self.counts[active].astype(np.float64)
        if len(active) < 3:
            return MaintenanceResult("quake_skip", 0.0, 0.0, len(active), len(active), 0, 0, 0, 0)
        hits = self.query_hits_prev[active].astype(np.float64)
        access = hits / max(hits.sum(), 1.0)
        median = max(float(np.median(sizes[sizes > 0])), 1.0)
        # Profiled scan cost: linear scan plus a small top-k sorting term.
        scan = sizes + 2.0 * np.sqrt(sizes)
        cost = access * scan
        changed = moved = 0
        for _ in range(max_actions):
            order = np.argsort(-cost, kind="stable")
            chosen = None
            for row in order:
                list_id = int(active[row])
                size = sizes[row]
                if size <= split_ratio * median:
                    continue
                parent = access[row] * scan[row]
                child_size = max(size / 2.0, 1.0)
                child_scan = child_size + 2.0 * np.sqrt(child_size)
                child = 2.0 * (alpha * access[row]) * child_scan
                if parent - child > tau:
                    chosen = list_id
                    break
            if chosen is None:
                break
            result = self.local_reindex([chosen], k_new=2, iters=iters)
            moved += result.vectors_moved
            changed += 1
            active = self._active_ids()
            sizes = self.counts[active].astype(np.float64)
            hits = self.query_hits_prev[active].astype(np.float64)
            access = hits / max(hits.sum(), 1.0)
            scan = sizes + 2.0 * np.sqrt(sizes)
            cost = access * scan
            median = max(float(np.median(sizes[sizes > 0])), 1.0)
            if len(active) >= self.max_nlist - 2:
                break
        after = len(self._active_ids())
        return MaintenanceResult(
            action="quake_cost_split",
            cpu_s=(process_time_ns() - start) / 1e9,
            wall_ms=0.0,
            lists_before=len(active),
            lists_after=after,
            lists_modified=changed * 2,
            vectors_moved=moved,
            clusters_created=changed,
            clusters_removed=0,
        )

    def quake_refined_split(
        self,
        *,
        max_actions: int = 1,
        neighbors: int = 8,
        split_ratio: float = 1.20,
        tau: float = 250e-6,
        alpha: float = 0.9,
        max_nlist_ratio: float = 1.30,
        iters: int = 8,
    ) -> MaintenanceResult:
        """Quake-style split followed by neighborhood refinement.

        The earlier `quake_cost_maintenance` split only the hot list. Quake's
        paper (Section 4.2.1) explicitly re-clusters the split partitions and
        their nearby centroids; its ablation shows that removing refinement
        lowers recall and increases total search time. This method implements
        that missing part on the common IVF backend.
        """
        start = process_time_ns()
        before = len(self._active_ids())
        changed = moved = created = merged = 0
        for _ in range(max_actions):
            active = self._active_ids()
            sizes = self.counts[active].astype(np.float64)
            if len(active) < 4:
                break
            hits = self.query_hits_prev[active].astype(np.float64)
            access = hits / max(hits.sum(), 1.0)
            median = max(float(np.median(sizes[sizes > 0])), 1.0)
            scan = sizes + 2.0 * np.sqrt(sizes)
            cost = access * scan
            order = np.argsort(-cost, kind="stable")
            chosen: int | None = None
            for row in order:
                if sizes[row] <= split_ratio * median:
                    continue
                parent = access[row] * scan[row]
                child_size = max(sizes[row] / 2.0, 1.0)
                child_scan = child_size + 2.0 * np.sqrt(child_size)
                child = 2.0 * (alpha * access[row]) * child_scan
                if parent - child > tau:
                    chosen = int(active[row])
                    break
            if chosen is None:
                break
            if len(active) >= int(round(self.base_nlist * max_nlist_ratio)):
                break
            group = [chosen] + self._neighbor_lists([chosen], neighbors)
            group = sorted(set(group))
            parents = self.centroids[group]
            result = self.local_reindex(
                group,
                k_new=len(group) + 1,
                iters=iters,
            )
            if result.vectors_moved == 0:
                break
            changed += 1
            moved += result.vectors_moved
            created += 1

            # Keep K bounded by merging a tiny, cold list when the index has
            # grown too far. Quake pairs this with a cost-delta test; here we
            # use a conservative size/access guard to avoid touching healthy
            # lists.
            if len(self._active_ids()) > int(round(self.base_nlist * 1.15)):
                fresh_active = self._active_ids()
                fresh_sizes = self.counts[fresh_active]
                fresh_hits = self.query_hits_prev[fresh_active]
                candidates = np.flatnonzero(
                    (fresh_sizes > 0)
                    & (fresh_sizes < max(10, int(np.median(fresh_sizes[fresh_sizes > 0]) * 0.25)))
                )
                if len(candidates):
                    victim = int(fresh_active[candidates[0]])
                    target = self._neighbor_lists([victim], 1)
                    if target:
                        merged_result = self.local_reindex(
                            [victim, target[0]],
                            k_new=1,
                            iters=iters,
                        )
                        moved += merged_result.vectors_moved
                        merged += 1
        after = len(self._active_ids())
        return MaintenanceResult(
            action="quake_refined_split",
            cpu_s=(process_time_ns() - start) / 1e9,
            wall_ms=0.0,
            lists_before=before,
            lists_after=after,
            lists_modified=changed * max(2, neighbors + 1) + merged * 2,
            vectors_moved=moved,
            clusters_created=created,
            clusters_removed=merged,
        )

    def shift_repair(
        self,
        *,
        max_actions: int = 2,
        neighbors: int = 4,
        risk_threshold: float = 0.35,
        size_cv_threshold: float = 0.35,
        max_size_ratio: float = 2.5,
        iters: int = 8,
    ) -> MaintenanceResult:
        """SHIFT scheduler v2: risk-weighted local repair under a write gate.

        The scheduler consumes only causal statistics available before the
        current query batch: size distribution, centroid drift, reconstruction
        residual, and prior-window query temperature.
        """
        start = process_time_ns()
        state, _ = self.state(update_count=0)
        active = self._active_ids()
        structural = (
            state.size_cv >= size_cv_threshold
            or state.size_max_ratio >= max_size_ratio
            or state.residual_ratio >= 1.10
        )
        if not structural and state.query_shift < 0.08:
            return MaintenanceResult("shift_skip", 0.0, 0.0, len(active), len(active), 0, 0, 0, 0)

        scores = state.list_scores
        order = np.argsort(-scores, kind="stable")
        max_score = float(scores[order[0]]) if len(order) else 0.0
        if max_score < risk_threshold and not structural:
            return MaintenanceResult("shift_skip", 0.0, 0.0, len(active), len(active), 0, 0, 0, 0)

        changed = moved = 0
        for row in order:
            if changed >= max_actions:
                break
            if scores[row] <= 0:
                break
            list_id = int(active[row])
            group = [list_id] + self._neighbor_lists([list_id], neighbors)
            result = self.local_reindex(group, k_new=len(group), iters=iters)
            moved += result.vectors_moved
            changed += 1
            active = self._active_ids()
            state, _ = self.state(update_count=0)
            scores = state.list_scores
            order = np.argsort(-scores, kind="stable")
        after = len(self._active_ids())
        return MaintenanceResult(
            action="shift_repair",
            cpu_s=(process_time_ns() - start) / 1e9,
            wall_ms=0.0,
            lists_before=len(active),
            lists_after=after,
            lists_modified=changed * (neighbors + 1),
            vectors_moved=moved,
            clusters_created=0,
            clusters_removed=0,
        )
