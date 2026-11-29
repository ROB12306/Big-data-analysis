from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

import numpy as np

from .config import StreamConfig
from .data import PreparedData


@dataclass
class Event:
    window: int
    insert_rows: np.ndarray
    delete_ids: np.ndarray
    online_rows: np.ndarray
    eval_rows: np.ndarray
    live_ids: np.ndarray

    def to_dict(self) -> dict[str, object]:
        return {
            "window": self.window,
            "inserts": len(self.insert_rows),
            "deletes": len(self.delete_ids),
            "online": len(self.online_rows),
            "eval": len(self.eval_rows),
            "live": len(self.live_ids),
        }


@dataclass
class Stream:
    scenario: str
    seed: int
    hotspot_group: tuple[int, ...]
    events: list[Event]
    hash: str
    metadata: dict[str, object]
    initial_rows: np.ndarray
    future_rows: np.ndarray


def choose_hotspot_group(
    data: PreparedData, config: StreamConfig, scenario: str
) -> tuple[int, ...]:
    eligible = np.setdiff1d(np.arange(len(data.base)), data.calibration, assume_unique=True)
    counts_future = np.bincount(data.base_regions[eligible], minlength=config.n_regions)
    counts_eval = np.bincount(data.query_regions[data.validation], minlength=config.n_regions)
    counts_online = np.bincount(data.query_regions[data.online], minlength=config.n_regions)
    required_future = int(
        config.inserts_per_window
        * (
            config.windows
            if scenario == "S1"
            else max(0, config.windows - config.drift_start + 1)
        )
        if scenario in {"S1", "S3", "S5"}
        else 0
    )
    required_eval = int(np.ceil(config.eval_queries * config.hotspot_fraction))
    required_online = int(np.ceil(config.online_per_window * config.hotspot_fraction))
    centers = data.monitor_centroids
    candidates: list[tuple[float, tuple[int, ...]]] = []
    for seed in range(config.n_regions):
        order = np.argsort(((centers - centers[seed]) ** 2).sum(axis=1), kind="stable")
        for group_size in range(4, min(16, config.n_regions) + 1):
            group = tuple(sorted(map(int, order[:group_size])))
            if counts_future[list(group)].sum() < required_future:
                continue
            if counts_eval[list(group)].sum() < required_eval:
                continue
            if counts_online[list(group)].sum() < required_online:
                continue
            score = float(counts_future[list(group)].sum()) - 1000.0 * group_size
            candidates.append((score, group))
            break
    if not candidates:
        for group_size in range(4, config.n_regions + 1):
            order = np.argsort(-counts_future, kind="stable")
            group = tuple(sorted(map(int, order[:group_size])))
            if counts_future[list(group)].sum() >= required_future:
                candidates.append((-1.0, group))
                break
    if not candidates:
        raise ValueError("no hotspot group has enough future/eval/online capacity")
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def generate_streams(data: PreparedData, config: StreamConfig) -> dict[tuple[str, int], Stream]:
    result: dict[tuple[str, int], Stream] = {}
    for scenario in config.scenarios:
        group = choose_hotspot_group(data, config, scenario)
        for seed in config.seeds:
            rng = np.random.default_rng(np.random.SeedSequence([seed, 991]))
            eligible = np.setdiff1d(
                np.arange(len(data.base)), data.calibration, assume_unique=True
            )
            in_group = np.isin(data.base_regions[eligible], group)
            hot_windows = (
                config.windows
                if scenario == "S1"
                else max(0, config.windows - config.drift_start + 1)
            )
            required_hot = int(
                round(config.inserts_per_window * config.hotspot_fraction) * hot_windows
            )
            required_cold = int(
                (
                    config.inserts_per_window * max(0, config.drift_start - 1)
                    if scenario in {"S3", "S5"}
                    else 0
                )
                + round(config.inserts_per_window * (1.0 - config.hotspot_fraction))
                * hot_windows
            )
            if scenario in {"S1", "S3", "S5"}:
                hot_pool = eligible[in_group]
                non_hot_pool = eligible[~in_group]
                if len(hot_pool) < required_hot:
                    raise ValueError(
                        f"hotspot group {group} has {len(hot_pool)} rows, "
                        f"need {required_hot}"
                    )
                hot_initial_count = max(
                    0, config.initial_size + required_cold - len(non_hot_pool)
                )
                non_hot_initial_count = config.initial_size - hot_initial_count
                if non_hot_initial_count < 0:
                    raise ValueError("hotspot allocation leaves no room for the initial index")
                initial_non_hot = rng.choice(
                    non_hot_pool, non_hot_initial_count, replace=False
                )
                cold_pool = np.setdiff1d(non_hot_pool, initial_non_hot, assume_unique=True)
                cold_future = (
                    rng.choice(cold_pool, required_cold, replace=False)
                    if required_cold
                    else np.empty(0, dtype=np.int64)
                )
                hot_initial = (
                    rng.choice(hot_pool, hot_initial_count, replace=False)
                    if hot_initial_count
                    else np.empty(0, dtype=np.int64)
                )
                hot_future_pool = np.setdiff1d(hot_pool, hot_initial, assume_unique=True)
                if len(hot_future_pool) < required_hot:
                    raise ValueError("hotspot group cannot supply initial and future rows")
                hot_future = rng.choice(hot_future_pool, required_hot, replace=False)
                future_rows = np.concatenate([cold_future, hot_future])
                initial_rows = np.concatenate([initial_non_hot, hot_initial])
                initial_pool = np.concatenate([non_hot_pool, hot_pool])
            else:
                initial_pool = eligible
                future_rows = np.empty(0, dtype=np.int64)
                if len(initial_pool) < config.initial_size:
                    raise ValueError("not enough rows for the initial index")
                initial_rows = rng.choice(initial_pool, config.initial_size, replace=False)
            if scenario == "S0":
                remaining = np.setdiff1d(eligible, initial_rows, assume_unique=True)
                future_rows = rng.choice(
                    remaining, config.windows * config.inserts_per_window, replace=False
                )
            result[scenario, seed] = generate_stream(
                data,
                scenario,
                seed,
                config,
                group,
                np.sort(initial_rows),
                rng.permutation(future_rows),
            )
    return result


def generate_stream(
    data: PreparedData,
    scenario: str,
    seed: int,
    config: StreamConfig,
    hotspot_group: tuple[int, ...],
    initial_rows: np.ndarray,
    future_rows: np.ndarray,
) -> Stream:
    insert_rng, delete_rng, online_rng, eval_rng = [
        np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(4)
    ]
    future_rows = np.asarray(future_rows, dtype=np.int64)
    in_hot = np.isin(data.base_regions[future_rows], hotspot_group)
    hot_future = future_rows[in_hot]
    cold_future = future_rows[~in_hot]
    hot_future = insert_rng.permutation(hot_future)
    cold_future = insert_rng.permutation(cold_future)
    uniform_future = insert_rng.permutation(future_rows)
    hot_cursor = cold_cursor = uniform_cursor = 0

    eval_pool = data.test if config.eval_pool == "test" else data.validation
    if config.eval_pool not in {"validation", "test"}:
        raise ValueError("eval_pool must be validation or test")
    hot_eval = eval_pool[np.isin(data.query_regions[eval_pool], hotspot_group)]
    cold_eval = eval_pool[~np.isin(data.query_regions[eval_pool], hotspot_group)]
    hot_online = data.online[np.isin(data.query_regions[data.online], hotspot_group)]
    cold_online = data.online[~np.isin(data.query_regions[data.online], hotspot_group)]
    if min(len(hot_eval), len(cold_eval), len(hot_online), len(cold_online)) == 0:
        raise ValueError("empty query stratum")

    active = np.sort(np.asarray(initial_rows, dtype=np.int64))
    active_set = set(map(int, active))
    used = set()
    events: list[Event] = []

    def mixed_queries(pool_hot: np.ndarray, pool_cold: np.ndarray, count: int, rng, hot: bool):
        if not hot:
            return rng.choice(np.concatenate([pool_hot, pool_cold]), count, replace=True)
        n_hot = int(round(count * config.hotspot_fraction))
        return rng.permutation(
            np.concatenate(
                [
                    rng.choice(pool_hot, n_hot, replace=len(pool_hot) < n_hot),
                    rng.choice(pool_cold, count - n_hot, replace=len(pool_cold) < count - n_hot),
                ]
            )
        )

    def cold_queries(pool: np.ndarray, count: int, rng):
        return rng.choice(pool, count, replace=len(pool) < count)

    initial_eval = eval_rng.choice(
        np.concatenate([hot_eval, cold_eval]), config.eval_queries, replace=False
    )
    events.append(
        Event(
            window=0,
            insert_rows=np.empty(0, dtype=np.int64),
            delete_ids=np.empty(0, dtype=np.int64),
            online_rows=np.empty(0, dtype=np.int64),
            eval_rows=np.sort(initial_eval),
            live_ids=np.sort(active),
        )
    )

    for window in range(1, config.windows + 1):
        after_drift = window >= config.drift_start
        if scenario == "S0":
            n_insert = config.inserts_per_window
            rows = uniform_future[uniform_cursor : uniform_cursor + n_insert]
            uniform_cursor += len(rows)
            query_is_hot = False
        elif scenario == "S2":
            rows = np.empty(0, dtype=np.int64)
            query_is_hot = after_drift
        elif scenario == "S1":
            n_hot = int(round(config.inserts_per_window * config.hotspot_fraction))
            n_cold = config.inserts_per_window - n_hot
            rows = np.concatenate(
                [
                    hot_future[hot_cursor : hot_cursor + n_hot],
                    cold_future[cold_cursor : cold_cursor + n_cold],
                ]
            )
            hot_cursor += n_hot
            cold_cursor += n_cold
            rows = insert_rng.permutation(rows)
            query_is_hot = False
        elif scenario == "S3":
            n_insert = config.inserts_per_window
            n_hot = int(round(n_insert * config.hotspot_fraction)) if after_drift else 0
            n_cold = n_insert - n_hot
            rows = np.concatenate(
                [
                    hot_future[hot_cursor : hot_cursor + n_hot],
                    cold_future[cold_cursor : cold_cursor + n_cold],
                ]
            )
            hot_cursor += n_hot
            cold_cursor += n_cold
            rows = insert_rng.permutation(rows)
            query_is_hot = after_drift
        elif scenario == "S5":
            n_insert = config.inserts_per_window
            n_hot = int(round(n_insert * config.hotspot_fraction)) if after_drift else 0
            n_cold = n_insert - n_hot
            rows = np.concatenate(
                [
                    hot_future[hot_cursor : hot_cursor + n_hot],
                    cold_future[cold_cursor : cold_cursor + n_cold],
                ]
            )
            hot_cursor += n_hot
            cold_cursor += n_cold
            rows = insert_rng.permutation(rows)
            query_is_hot = after_drift
        else:
            raise ValueError(f"unknown scenario {scenario}")

        insert_ids = data.base_ids[rows].astype(np.int64)
        if len(insert_ids):
            if len(np.unique(insert_ids)) != len(insert_ids):
                raise AssertionError("duplicate insert IDs")
            if set(map(int, insert_ids)) & (active_set | used):
                raise AssertionError("insert reuses an existing ID")
            active_set.update(map(int, insert_ids))
            used.update(map(int, insert_ids))
            active = np.sort(np.concatenate([active, insert_ids]))

        delete_ids = np.empty(0, dtype=np.int64)
        if scenario == "S5":
            delete_ids = delete_rng.choice(active, config.inserts_per_window, replace=False)
            active_set.difference_update(map(int, delete_ids))
            active = np.sort(np.setdiff1d(active, delete_ids, assume_unique=True))

        if scenario == "S1":
            online_rows = cold_queries(cold_online, config.online_per_window, online_rng)
            eval_rows = cold_queries(cold_eval, config.eval_queries, eval_rng)
        else:
            online_rows = mixed_queries(
                hot_online, cold_online, config.online_per_window, online_rng, query_is_hot
            )
            eval_rows = mixed_queries(
                hot_eval, cold_eval, config.eval_queries, eval_rng, query_is_hot
            )
        events.append(
            Event(
                window=window,
                insert_rows=rows.astype(np.int64),
                delete_ids=delete_ids.astype(np.int64),
                online_rows=online_rows.astype(np.int64),
                eval_rows=np.sort(eval_rows.astype(np.int64)),
                live_ids=active.copy(),
            )
        )

    digest = hashlib.sha256()
    digest.update(
        json.dumps(
            {
                "scenario": scenario,
                "seed": seed,
                "group": hotspot_group,
                "config": config.__dict__,
            },
            sort_keys=True,
        ).encode()
    )
    for event in events:
        for key in ("insert_rows", "delete_ids", "online_rows", "eval_rows", "live_ids"):
            array = np.asarray(getattr(event, key), dtype=np.int64)
            digest.update(np.asarray(array.shape, dtype=np.int64).tobytes())
            digest.update(array.tobytes())
    metadata = {
        "scenario": scenario,
        "seed": seed,
        "hotspot_group": list(hotspot_group),
        "hot_future": len(hot_future),
        "cold_future": len(cold_future),
        "events": [event.to_dict() for event in events],
    }
    return Stream(
        scenario=scenario,
        seed=seed,
        hotspot_group=hotspot_group,
        events=events,
        hash=digest.hexdigest(),
        metadata=metadata,
        initial_rows=np.sort(initial_rows),
        future_rows=future_rows,
    )

