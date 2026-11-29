from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import faiss
import h5py
import numpy as np

from .config import DataConfig


DATASETS = {
    "sift": {
        "file": "sift-128-euclidean.hdf5",
        "dimension": 128,
        "angular": False,
        "url": "https://ann-benchmarks.com/sift-128-euclidean.hdf5",
    },
    "glove": {
        "file": "glove-100-angular.hdf5",
        "dimension": 100,
        "angular": True,
        "url": "https://ann-benchmarks.com/glove-100-angular.hdf5",
    },
}


@dataclass
class PreparedData:
    name: str
    dimension: int
    angular: bool
    base: np.ndarray
    queries: np.ndarray
    base_ids: np.ndarray
    query_ids: np.ndarray
    calibration: np.ndarray
    initial: np.ndarray
    future: np.ndarray
    online: np.ndarray
    validation: np.ndarray
    test: np.ndarray
    monitor_centroids: np.ndarray
    base_regions: np.ndarray
    query_regions: np.ndarray
    path: Path

    def live_vectors(self, rows_or_ids: np.ndarray, *, by_id: bool = False) -> np.ndarray:
        if by_id:
            if not hasattr(self, "_id_to_row"):
                order = np.argsort(self.base_ids)
                self._id_order = order
                self._id_sorted = self.base_ids[order]
            pos = np.searchsorted(self._id_sorted, rows_or_ids)
            if not np.array_equal(self._id_sorted[pos], rows_or_ids):
                raise KeyError("unknown live ID")
            return self.base[self._id_order[pos]]
        return self.base[rows_or_ids]

    @property
    def id_order(self) -> np.ndarray:
        if not hasattr(self, "_id_order"):
            self._id_order = np.argsort(self.base_ids)
        return self._id_order

    @property
    def id_sorted(self) -> np.ndarray:
        if not hasattr(self, "_id_sorted"):
            self._id_sorted = self.base_ids[self.id_order]
        return self._id_sorted

    def rows_for_ids(self, ids: np.ndarray) -> np.ndarray:
        ids = np.asarray(ids, dtype=np.int64)
        pos = np.searchsorted(self.id_sorted, ids)
        if pos.size and int(pos.max()) >= len(self.id_sorted):
            raise KeyError("unknown live ID")
        if not np.array_equal(self.id_sorted[pos], ids):
            raise KeyError("unknown live ID")
        return self.id_order[pos]


def prepare_dataset(config: DataConfig) -> PreparedData:
    spec = DATASETS[config.name]
    root = Path(config.root)
    raw = root / "raw" / spec["file"]
    out = root / "processed" / config.name
    out.mkdir(parents=True, exist_ok=True)
    if not raw.exists():
        raise FileNotFoundError(f"missing {raw}; download it from {spec['url']}")

    with h5py.File(raw, "r") as handle:
        base = np.asarray(handle["train"], dtype=np.float32)
        queries = np.asarray(handle["test"], dtype=np.float32)
    if base.shape[1] != spec["dimension"] or queries.shape[1] != spec["dimension"]:
        raise ValueError(f"unexpected shapes {base.shape} {queries.shape}")
    if spec["angular"]:
        faiss.normalize_L2(base)
        faiss.normalize_L2(queries)
    if not np.isfinite(base[:100]).all() or not np.isfinite(queries[:100]).all():
        raise ValueError("non-finite vectors")

    rng = np.random.default_rng(config.seed)
    perm = rng.permutation(len(base))
    need = config.calibration + config.initial
    if need >= len(base):
        raise ValueError("dataset too small for requested split")
    calibration = np.sort(perm[: config.calibration])
    initial = np.sort(perm[config.calibration : need])
    future = np.sort(perm[need:])
    qperm = rng.permutation(len(queries))
    qneed = config.online_queries + config.validation_queries + config.test_queries
    if qneed > len(queries):
        raise ValueError("not enough queries")
    online = np.sort(qperm[: config.online_queries])
    validation = np.sort(
        qperm[config.online_queries : config.online_queries + config.validation_queries]
    )
    test = np.sort(
        qperm[
            config.online_queries + config.validation_queries : config.online_queries
            + config.validation_queries
            + config.test_queries
        ]
    )
    base_ids = np.arange(len(base), dtype=np.int64)
    query_ids = np.arange(len(queries), dtype=np.int64)

    np.save(out / "base.npy", base, allow_pickle=False)
    np.save(out / "queries.npy", queries, allow_pickle=False)
    np.savez(
        out / "splits.npz",
        calibration=calibration,
        initial=initial,
        future=future,
        online=online,
        validation=validation,
        test=test,
        base_ids=base_ids,
        query_ids=query_ids,
    )

    monitor_centroids, base_regions, query_regions = _fit_monitor_lattice(
        base[calibration], base, queries, n_regions=64, seed=config.seed
    )
    np.save(out / "monitor_centroids.npy", monitor_centroids)
    np.save(out / "base_regions.npy", base_regions)
    np.save(out / "query_regions.npy", query_regions)
    meta = {
        "name": config.name,
        "source": spec["url"],
        "dimension": spec["dimension"],
        "angular": spec["angular"],
        "base_count": len(base),
        "query_count": len(queries),
        "split_sizes": {
            "calibration": len(calibration),
            "initial": len(initial),
            "future": len(future),
            "online": len(online),
            "validation": len(validation),
            "test": len(test),
        },
        "config": config.__dict__,
        "sha256": _sha256(raw),
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    return load_dataset(config.name, config.root)


def load_dataset(name: str, root: str = "data") -> PreparedData:
    spec = DATASETS[name]
    out = Path(root) / "processed" / name
    base = np.load(out / "base.npy", mmap_mode="r")
    queries = np.load(out / "queries.npy", mmap_mode="r")
    split = np.load(out / "splits.npz")
    meta = json.loads((out / "meta.json").read_text())
    return PreparedData(
        name=name,
        dimension=int(meta["dimension"]),
        angular=bool(meta["angular"]),
        base=base,
        queries=queries,
        base_ids=split["base_ids"],
        query_ids=split["query_ids"],
        calibration=split["calibration"],
        initial=split["initial"],
        future=split["future"],
        online=split["online"],
        validation=split["validation"],
        test=split["test"],
        monitor_centroids=np.load(out / "monitor_centroids.npy"),
        base_regions=np.load(out / "base_regions.npy"),
        query_regions=np.load(out / "query_regions.npy"),
        path=out,
    )


def assign_regions(vectors: np.ndarray, centroids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    index = faiss.IndexFlatL2(centroids.shape[1])
    index.add(np.ascontiguousarray(centroids, dtype=np.float32))
    distances, labels = index.search(np.ascontiguousarray(vectors, dtype=np.float32), 1)
    return labels[:, 0].astype(np.int64), distances[:, 0].astype(np.float32)


def _fit_monitor_lattice(
    sample: np.ndarray,
    base: np.ndarray,
    queries: np.ndarray,
    *,
    n_regions: int,
    seed: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    kmeans = faiss.Kmeans(
        sample.shape[1],
        n_regions,
        niter=25,
        verbose=False,
        seed=seed,
        nredo=1,
        min_points_per_centroid=20,
    )
    kmeans.train(np.ascontiguousarray(sample, dtype=np.float32))
    centroids = np.ascontiguousarray(kmeans.centroids, dtype=np.float32)
    base_regions, _ = assign_regions(base, centroids)
    query_regions, _ = assign_regions(queries, centroids)
    return centroids, base_regions, query_regions


def exact_topk(
    vectors: np.ndarray,
    ids: np.ndarray,
    queries: np.ndarray,
    k: int,
    *,
    threads: int = 16,
) -> np.ndarray:
    cpu = faiss.StandardGpuResources() if faiss.get_num_gpus() > 0 else None
    index = faiss.IndexFlatL2(vectors.shape[1])
    if cpu is None:
        faiss.omp_set_num_threads(max(1, threads))
        flat = index
    else:
        flat = faiss.index_cpu_to_gpu(cpu, 0, index)
    flat.add(np.ascontiguousarray(vectors, dtype=np.float32))
    _, labels = flat.search(np.ascontiguousarray(queries, dtype=np.float32), k)
    if labels.size and int(labels.max()) >= len(ids):
        raise RuntimeError("faiss returned an invalid row")
    return np.asarray(ids)[labels].astype(np.int64)


def recall_at_k(found: np.ndarray, truth: np.ndarray) -> float:
    if found.shape != truth.shape:
        raise ValueError(f"shape mismatch {found.shape} != {truth.shape}")
    hits = 0
    for row_found, row_truth in zip(found, truth):
        hits += len(set(row_found.tolist()) & set(row_truth.tolist()))
    return hits / truth.size


def _sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

