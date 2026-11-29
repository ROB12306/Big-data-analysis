from __future__ import annotations

import numpy as np

from shiftann.benchmarks.ivf import DynamicIVF
from shiftann.data import recall_at_k


def _truth(vectors, ids, queries, k=10):
    out = []
    for query in queries:
        distance = ((vectors - query) ** 2).sum(axis=1)
        order = np.lexsort((ids, distance))[:k]
        out.append(ids[order])
    return np.stack(out)


def test_dynamic_ivf_insert_delete_and_exact_all_probe():
    rng = np.random.default_rng(7)
    vectors = rng.standard_normal((1800, 12), dtype=np.float32)
    queries = rng.standard_normal((40, 12), dtype=np.float32)
    index = DynamicIVF(12, 24, 2200, seed=9, threads=1)
    index.build(vectors[:1500], np.arange(1500))
    index.reset_update_stats()
    index.insert(vectors[1500:1800], np.arange(1500, 1800))
    # Deleting a just-inserted ID is the S5 event ordering exercised by the
    # benchmark runner.
    index.remove(np.arange(1700, 1720))
    live = ~np.isin(np.arange(1800), np.arange(1700, 1720))
    live_vectors = vectors[live]
    live_ids = np.arange(1800)[live]
    result = index.query(queries, index.active.sum(), k=10)
    truth = _truth(live_vectors, live_ids, queries, 10)
    assert recall_at_k(result.ids, truth) == 1.0
    assert index.live_count == 1780
    assert index.counts.sum() == index.live_count
    state, _ = index.state(update_count=320)
    assert 0.0 < state.update_topk_share <= 1.0


def test_local_reindex_preserves_live_set_and_all_probe_recall():
    rng = np.random.default_rng(11)
    vectors = rng.standard_normal((2400, 10), dtype=np.float32)
    queries = rng.standard_normal((30, 10), dtype=np.float32)
    index = DynamicIVF(10, 16, 3000, seed=2, threads=1)
    index.build(vectors[:2000], np.arange(2000))
    result = index.local_reindex(index._active_ids()[:4].tolist(), k_new=4)
    assert result.vectors_moved > 0
    assert index.counts.sum() == index.live_count
    found = index.query(queries, index.active.sum(), k=10)
    truth = _truth(vectors[:2000], np.arange(2000), queries, 10)
    assert recall_at_k(found.ids, truth) == 1.0
    index.full_rebuild(iters=5)
    assert index.counts.sum() == index.live_count


def test_dedrift_and_ada_keep_every_live_vector_listed_once():
    rng = np.random.default_rng(13)
    vectors = rng.standard_normal((2500, 8), dtype=np.float32)
    index = DynamicIVF(8, 20, 3000, seed=3, threads=1)
    index.build(vectors[:2200], np.arange(2200))
    index.reset_update_stats()
    index.insert(vectors[2200:], np.arange(2200, 2500))
    index.dedrift_split(largest=4)
    index.ada_ivf(threshold=0.1, max_actions=2)
    active = index._active_ids()
    listed = np.concatenate([index.lists[int(list_id)] for list_id in active])
    assert len(np.unique(listed)) == index.live_count
    assert index.counts.sum() == index.live_count
