from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class DataConfig:
    name: str = "sift"
    root: str = "data"
    calibration: int = 50_000
    initial: int = 700_000
    online_queries: int = 4_000
    validation_queries: int = 3_000
    test_queries: int = 3_000
    seed: int = 42


@dataclass
class StreamConfig:
    scenarios: list[str] = field(default_factory=lambda: ["S0", "S2", "S3", "S5"])
    seeds: list[int] = field(default_factory=lambda: [42, 43, 44])
    windows: int = 12
    inserts_per_window: int = 8_000
    online_per_window: int = 1_200
    eval_queries: int = 300
    hotspot_fraction: float = 0.95
    drift_start: int = 6
    initial_size: int = 650_000
    eval_pool: str = "validation"
    n_regions: int = 64
    region_group_size: int = 3


@dataclass
class IndexConfig:
    backend: str = "quake"
    nlist: int = 512
    nprobes: list[int] = field(default_factory=lambda: [8, 12, 16, 24, 32, 48, 64])
    target_recall: float = 0.92
    threads: int = 1
    quake_window_size: int = 1_200
    min_partition_size: int = 100
    max_partition_size: int = 3_000


@dataclass
class RunConfig:
    data: DataConfig = field(default_factory=DataConfig)
    stream: StreamConfig = field(default_factory=StreamConfig)
    index: IndexConfig = field(default_factory=IndexConfig)
    methods: list[str] = field(
        default_factory=lambda: ["Frozen", "Clock", "ScanOnly", "SHIFT-Maint", "SHIFT-Arbitrate"]
    )
    budget_fractions: list[float] = field(default_factory=lambda: [0.05, 0.15, 0.40])
    clock_periods: list[int] = field(default_factory=lambda: [2, 4, 6])
    update_threshold: int = 20_000
    out_dir: str = "results"
    run_name: str = "pilot-sift"
    seed: int = 42

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def load(cls, path: str | Path) -> "RunConfig":
        raw = yaml.safe_load(Path(path).read_text())
        return cls(
            data=DataConfig(**raw.get("data", {})),
            stream=StreamConfig(**raw.get("stream", {})),
            index=IndexConfig(**raw.get("index", {})),
            **{k: v for k, v in raw.items() if k not in {"data", "stream", "index"}},
        )

    def save(self, path: str | Path) -> None:
        Path(path).write_text(yaml.safe_dump(self.to_dict(), sort_keys=False))

