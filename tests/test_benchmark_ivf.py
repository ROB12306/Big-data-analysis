from __future__ import annotations

import numpy as np

from shiftann.benchmarks.ivf import DynamicIVF
from shiftann.benchmarks.ivf import IndexState
from shiftann.benchmarks.methods import ShiftRouter
from shiftann.benchmarks.run import _control_probe_for_recall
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


def test_quake_refined_split_keeps_live_set_and_reassigns_neighbors():
    rng = np.random.default_rng(17)
    vectors = rng.standard_normal((3000, 8), dtype=np.float32)
    index = DynamicIVF(8, 20, 4000, seed=4, threads=1)
    index.build(vectors[:2500], np.arange(2500))
    index.reset_update_stats()
    index.insert(vectors[2500:], np.arange(2500, 3000))
    index.query(vectors[:20], 8, k=10)
    index.query(vectors[:20], 8, k=10)
    before = int(index.active.sum())
    result = index.quake_refined_split(
        max_actions=1,
        neighbors=4,
        split_ratio=0.10,
        tau=0.0,
    )
    assert result.vectors_moved > 0
    assert int(index.active.sum()) == before + 1
    assert index.counts.sum() == index.live_count
    active = index._active_ids()
    listed = np.concatenate([index.lists[int(list_id)] for list_id in active])
    assert len(np.unique(listed)) == index.live_count


def test_adaptive_radius_pruning_is_lossless_when_all_probe():
    rng = np.random.default_rng(23)
    vectors = rng.standard_normal((5000, 12), dtype=np.float32)
    queries = rng.standard_normal((30, 12), dtype=np.float32)
    index = DynamicIVF(12, 40, 6000, seed=5, threads=1)
    index.build(vectors[:4500], np.arange(4500))
    full = index.query(queries, int(index.active.sum()), k=10)
    pruned = index.query(
        queries,
        int(index.active.sum()),
        k=10,
        adaptive_prune=True,
    )
    assert np.array_equal(full.ids, pruned.ids)
    assert np.all(pruned.lists_scanned <= full.lists_scanned)


def test_grouped_query_matches_per_query_topk():
    rng = np.random.default_rng(29)
    vectors = rng.standard_normal((4000, 16), dtype=np.float32)
    queries = rng.standard_normal((60, 16), dtype=np.float32)
    index = DynamicIVF(16, 64, 5000, seed=6, threads=1)
    index.build(vectors[:3200], np.arange(3200))
    index.reset_update_stats()
    index.insert(vectors[3200:], np.arange(3200, 4000))
    index.remove(np.arange(3300, 3360))
    for nprobe in (1, 4, 16, 64):
        per_query = index.query(queries, nprobe, k=10)
        grouped = index.query_grouped(queries, nprobe, k=10)
        assert np.array_equal(per_query.ids, grouped.ids)
        assert np.allclose(
            per_query.distances, grouped.distances, atol=1e-4, rtol=1e-5
        )


def _router_state(**overrides):
    values = dict(
        nlist=512,
        live_size=660_000,
        size_cv=0.28,
        size_max_ratio=2.4,
        residual_mean=1.0,
        residual_ratio=1.0,
        centroid_drift_mean=0.01,
        centroid_drift_p95=0.02,
        query_shift=0.1,
        query_entropy=1.0,
        access_hhi=0.01,
        update_topk_share=0.2,
        update_hhi=0.02,
        update_fraction=0.01,
        list_sizes=np.ones(512),
        list_scores=np.ones(512),
    )
    values.update(overrides)
    return IndexState(**values)


def test_shift_router_routes_scan_repair_and_split():
    router = ShiftRouter(write_threshold=1, period=1)
    kwargs = dict(
        window=7,
        updates=10_000,
        updates_since=10_000,
        last_p95_ms=2.0,
        reference_p95_ms=1.0,
        initial_live_size=650_000,
    )
    scan = router.decide(
        None,
        _router_state(live_size=700_000, query_shift=0.5),
        **kwargs,
    )
    assert not scan.maintain and scan.reason == "router_high_query_shift_scan"

    stable = router.decide(
        None,
        _router_state(live_size=650_000, size_max_ratio=3.0),
        **kwargs,
    )
    assert stable.maintain and stable.reason == "router_stable_repair"

    split = router.decide(
        None,
        _router_state(live_size=700_000, size_cv=0.35, query_shift=0.1),
        **kwargs,
    )
    assert split.maintain and split.reason == "router_growth_split"

    diffuse = router.decide(
        None,
        _router_state(update_topk_share=0.01, size_max_ratio=4.0),
        **kwargs,
    )
    assert not diffuse.maintain and diffuse.reason == "router_scan"


def test_geometric_aps_uses_early_termination_with_high_overlap():
    rng = np.random.default_rng(29)
    vectors = rng.standard_normal((5000, 16), dtype=np.float32)
    queries = rng.standard_normal((30, 16), dtype=np.float32)
    index = DynamicIVF(16, 40, 6000, seed=7, threads=1)
    index.build(vectors[:4500], np.arange(4500))
    full = index.query(queries, int(index.active.sum()), k=10)
    aps = index.query_geometric_aps(
        queries,
        int(index.active.sum()),
        target_recall=0.90,
        k=10,
    )
    hits = sum(len(set(a) & set(b)) for a, b in zip(full.ids, aps.ids))
    overlap = hits / full.ids.size
    assert aps.lists_scanned.mean() < full.lists_scanned.mean()
    assert overlap > 0.95


def test_recall_control_increases_probe_to_monitor_target():
    rng = np.random.default_rng(31)
    vectors = rng.standard_normal((4000, 12), dtype=np.float32)
    queries = rng.standard_normal((24, 12), dtype=np.float32)
    index = DynamicIVF(12, 32, 5000, seed=8, threads=1)
    index.build(vectors[:3600], np.arange(3600))
    probe, recall, cpu, evaluations = _control_probe_for_recall(
        index,
        queries,
        start_probe=1,
        max_probe=32,
        target_recall=0.95,
        k=10,
        threads=1,
    )
    assert probe >= 1
    assert recall >= 0.95
    assert cpu >= 0.0
    assert evaluations >= 1


def test_grouped_scan_matches_per_query_scan():
    rng = np.random.default_rng(37)
    vectors = rng.standard_normal((3000, 10), dtype=np.float32)
    queries = rng.standard_normal((40, 10), dtype=np.float32)
    index = DynamicIVF(10, 24, 4000, seed=9, threads=1)
    index.build(vectors[:2600], np.arange(2600))
    per_query = index.query(queries, 8, k=10)
    grouped = index.query_grouped(queries, 8, k=10)
    for left, right in zip(per_query.ids, grouped.ids):
        assert set(left.tolist()) == set(right.tolist())
