from __future__ import annotations

import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np
import pandas as pd

from .backend import QuakeBackend
from .config import RunConfig
from .data import exact_topk, load_dataset, recall_at_k
from .streams import generate_streams


def run(config: RunConfig, out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = load_dataset(config.data.name, config.data.root)
    streams = generate_streams(data, config.stream)
    rows = []
    for (scenario, seed), stream in streams.items():
        event = stream.events[-1]
        live_vectors = np.ascontiguousarray(
            data.base[data.rows_for_ids(event.live_ids)], dtype=np.float32
        )
        queries = np.ascontiguousarray(
            data.queries[event.eval_rows], dtype=np.float32
        )
        truth_start = perf_counter_ns()
        truth = exact_topk(
            live_vectors,
            event.live_ids,
            queries,
            10,
            threads=max(8, config.index.threads),
        )
        truth_s = (perf_counter_ns() - truth_start) / 1e9
        backend = QuakeBackend(config.index)
        build_cpu, build_wall = backend.build(live_vectors, event.live_ids)
        result = backend.search(
            queries,
            10,
            track_hits=False,
            warmup=3,
        )
        rows.append(
            {
                "scenario": scenario,
                "seed": seed,
                "stream_hash": stream.hash,
                "window": event.window,
                "live_size": len(event.live_ids),
                "nlist": backend.nlist(),
                "nprobe": 10,
                "recall": recall_at_k(result.ids, truth),
                "p95_ms": float(np.percentile(result.wall_ms, 95)),
                "mean_ms": float(np.mean(result.wall_ms)),
                "build_cpu_s": build_cpu,
                "build_wall_ms": build_wall,
                "truth_cpu_s": truth_s,
            }
        )
        del backend
    frame = pd.DataFrame(rows)
    frame.to_csv(out / "rebuild_reference.csv", index=False)
    (out / "rebuild_reference.json").write_text(
        json.dumps({"status": "completed", "rows": len(frame)}, indent=2)
    )
    return out

