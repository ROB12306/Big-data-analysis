from __future__ import annotations

import numpy as np

from shiftann.data import exact_topk, recall_at_k
from shiftann.policies import (
    Clock,
    Frozen,
    PolicyContext,
    ScanOnly,
    ShiftArbitrate,
)


def test_exact_topk_and_recall():
    rng = np.random.default_rng(0)
    x = rng.standard_normal((500, 8), dtype=np.float32)
    ids = np.arange(500, dtype=np.int64)
    q = x[:20] + 0.01 * rng.standard_normal((20, 8), dtype=np.float32)
    truth = exact_topk(x, ids, q, 10, threads=1)
    brute = []
    for row in q:
        distances = ((x - row) ** 2).sum(axis=1)
        order = np.lexsort((ids, distances))[:10]
        brute.append(ids[order])
    brute = np.stack(brute)
    assert np.array_equal(truth, brute)
    assert np.isclose(recall_at_k(truth, brute), 1.0)


def test_policy_shapes():
    context = PolicyContext(
        window=4,
        base_probe=10,
        max_probe=100,
        nlist=100,
        risk=0.02,
        probe_gap=0.08,
        extra_probe_cpu_per_query=1e-6,
        since_maintenance=4,
        reference_p95_ms=1.0,
        last_online_p95_ms=1.1,
        global_growth=0.01,
    )
    assert Frozen().decide(context).nprobe == 10
    assert Clock(4).decide(context).maintain
    assert ScanOnly().decide(context).nprobe == 20
    assert ShiftArbitrate().decide(context).maintain


def test_single_thread_settings():
    from shiftann.config import IndexConfig

    config = IndexConfig()
    assert config.threads == 1
    assert config.min_partition_size < config.max_partition_size

