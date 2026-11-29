from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .ivf import DynamicIVF, IndexState, MaintenanceResult


@dataclass
class MethodDecision:
    maintain: bool
    reason: str
    nprobe_multiplier: float = 1.0


class MaintenanceMethod:
    name = "base"
    requires_monitoring = False

    def reset(self) -> None:
        pass

    def decide(
        self,
        backend: DynamicIVF,
        state: IndexState,
        *,
        window: int,
        updates: int,
        updates_since: int,
        last_p95_ms: float | None,
        reference_p95_ms: float,
        budget_s: float,
    ) -> MethodDecision:
        raise NotImplementedError

    def maintain(self, backend: DynamicIVF, state: IndexState) -> MaintenanceResult:
        raise NotImplementedError


class Frozen(MaintenanceMethod):
    name = "Frozen"

    def decide(self, backend, state, **kwargs):
        return MethodDecision(False, "frozen")

    def maintain(self, backend, state):
        raise RuntimeError("Frozen never maintains")


class PeriodicFull(MaintenanceMethod):
    name = "PeriodicFull"
    requires_monitoring = True

    def __init__(self, period: int = 2):
        self.period = max(1, int(period))

    def decide(self, backend, state, *, window, **kwargs):
        due = window > 0 and window % self.period == 0
        return MethodDecision(due, "periodic_full" if due else "not_due")

    def maintain(self, backend, state):
        return backend.full_rebuild()


class PeriodicLocal(MaintenanceMethod):
    name = "PeriodicLocal"
    requires_monitoring = True

    def __init__(self, period: int = 2, lists: int = 2, neighbors: int = 4):
        self.period = max(1, int(period))
        self.lists = max(1, int(lists))
        self.neighbors = max(1, int(neighbors))

    def decide(self, backend, state, *, window, **kwargs):
        due = window > 0 and window % self.period == 0
        return MethodDecision(due, "periodic_local" if due else "not_due")

    def maintain(self, backend, state):
        active = backend._active_ids()
        if not len(active):
            return MaintenanceResult("periodic_local_skip", 0, 0, 0, 0, 0, 0, 0, 0)
        sizes = backend.counts[active]
        order = np.argsort(-sizes, kind="stable")[: self.lists]
        selected = [int(active[row]) for row in order]
        group = sorted(
            set(selected + backend._neighbor_lists(selected, self.neighbors))
        )
        return backend.local_reindex(group, k_new=len(group))


class DeDriftSplit(MaintenanceMethod):
    name = "DeDrift"
    requires_monitoring = True

    def __init__(self, largest: int = 8):
        self.largest = max(2, int(largest))

    def decide(self, backend, state, *, window, updates, **kwargs):
        due = window > 0 and updates > 0
        return MethodDecision(due, "dedrift_update" if due else "not_due")

    def maintain(self, backend, state):
        return backend.dedrift_split(largest=self.largest)


class SPFreshLIRE(MaintenanceMethod):
    name = "SPFresh-LIRE"
    requires_monitoring = True

    def __init__(self, max_size: int = 3_000, min_size: int = 120):
        self.max_size = int(max_size)
        self.min_size = int(min_size)

    def decide(self, backend, state, *, window, updates, **kwargs):
        due = window > 0 and updates > 0
        return MethodDecision(due, "lire_update" if due else "not_due")

    def maintain(self, backend, state):
        return backend.lire(max_size=self.max_size, min_size=self.min_size)


class AdaIvf(MaintenanceMethod):
    name = "Ada-IVF"
    requires_monitoring = True

    def __init__(self, threshold: float = 0.55, neighbors: int = 4):
        self.threshold = float(threshold)
        self.neighbors = int(neighbors)

    def decide(self, backend, state, *, window, updates, **kwargs):
        due = window > 0 and updates > 0
        return MethodDecision(due, "ada_indicators" if due else "not_due")

    def maintain(self, backend, state):
        return backend.ada_ivf(threshold=self.threshold, neighbors=self.neighbors)


class QuakeCost(MaintenanceMethod):
    name = "Quake-Cost"
    requires_monitoring = True

    def decide(self, backend, state, *, window, updates, **kwargs):
        due = window > 0 and updates > 0
        return MethodDecision(due, "cost_model" if due else "not_due")

    def maintain(self, backend, state):
        return backend.quake_cost_maintenance()


class GrowthScan(MaintenanceMethod):
    """No-maintenance control that preserves the original scan fraction."""

    name = "GrowthScan"
    requires_monitoring = True

    def decide(
        self,
        backend,
        state,
        *,
        initial_live_size,
        **kwargs,
    ):
        growth = state.live_size / max(initial_live_size, 1)
        multiplier = min(1.8, max(1.0, growth))
        return MethodDecision(False, "growth_scan", multiplier)

    def maintain(self, backend, state):
        raise RuntimeError("GrowthScan never maintains")


class ShiftPolicy(MaintenanceMethod):
    name = "SHIFT"
    requires_monitoring = True

    def __init__(
        self,
        *,
        write_threshold: int = 10_000,
        period: int = 1,
        budget_fraction: float | None = None,
        initial_budget_s: float = 0.0,
    ):
        self.write_threshold = int(write_threshold)
        self.period = max(1, int(period))
        self.budget_fraction = budget_fraction
        self.initial_budget_s = float(initial_budget_s)
        self.budget_s = self.initial_budget_s
        self.cost_per_vector = 8e-7

    def reset(self):
        self.budget_s = self.initial_budget_s
        self.cost_per_vector = 8e-7

    def decide(
        self,
        backend,
        state,
        *,
        window,
        updates,
        updates_since,
        last_p95_ms,
        reference_p95_ms,
        budget_s,
        **kwargs,
    ):
        if window == 0 or window % self.period != 0:
            return MethodDecision(False, "initial")
        write_due = updates_since >= self.write_threshold or updates > 0
        structural = (
            state.size_cv >= 0.35
            or state.size_max_ratio >= 2.5
            or state.residual_ratio >= 1.10
            or state.centroid_drift_p95 >= 0.20
        )
        latency_due = (
            last_p95_ms is not None
            and reference_p95_ms > 0
            and last_p95_ms / reference_p95_ms >= 1.04
        )
        if not (write_due and (structural or latency_due or state.query_shift >= 0.08)):
            return MethodDecision(False, "gate_skip")
        # Local repair can only pay off when the current write burst is
        # spatially concentrated enough for a small candidate set to cover it.
        local_coverage_floor = max(0.10, 8.0 / max(state.nlist, 1))
        if (
            state.update_topk_share < local_coverage_floor
            and state.residual_ratio < 1.15
        ):
            return MethodDecision(False, "diffuse_writes_skip")
        if self.budget_fraction is not None:
            if self.budget_s <= 0:
                return MethodDecision(False, "budget_empty")
            active = backend._active_ids()
            order = np.argsort(-state.list_scores, kind="stable")
            eligible = 0
            estimated_vectors = 0
            for row in order:
                if state.list_scores[row] <= 0:
                    break
                group = [int(active[row])] + backend._neighbor_lists(
                    [int(active[row])], 4
                )
                trial = len(
                    np.unique(
                        np.concatenate(
                            [backend.lists[list_id] for list_id in group]
                        )
                    )
                )
                if (estimated_vectors + trial) * self.cost_per_vector > self.budget_s:
                    break
                estimated_vectors += trial
                eligible += 1
            if eligible == 0:
                return MethodDecision(False, "budget_too_small")
            return MethodDecision(True, "budgeted_shift")
        return MethodDecision(True, "shift_gate")

    def maintain(self, backend, state):
        before_budget = self.budget_s
        result = backend.shift_repair(max_actions=2, neighbors=4)
        if result.vectors_moved > 0:
            observed = result.cpu_s / result.vectors_moved
            self.cost_per_vector = 0.7 * self.cost_per_vector + 0.3 * observed
        if self.budget_fraction is not None:
            self.budget_s = max(0.0, before_budget - result.cpu_s)
        return result

    def accrue(self, online_cpu_s: float):
        if self.budget_fraction is not None:
            self.budget_s += self.budget_fraction * online_cpu_s


class ShiftArbitrate(ShiftPolicy):
    """Choose between local repair and extra scan under one CPU budget.

    This is the direct SHIFT research question: when data growth alone reduces
    the scanned fraction, widening nprobe may be cheaper than restructuring.
    The method first pays for cheap O(nlist) monitoring, then spends its
    maintenance budget on local repair only when the structural signal is
    strong; otherwise it preserves the scan fraction as the live set grows.
    """

    name = "SHIFT-Arbitrate"

    def __init__(self, **kwargs):
        super().__init__(budget_fraction=0.15, initial_budget_s=1.0, **kwargs)

    def decide(
        self,
        backend,
        state,
        *,
        window,
        updates,
        updates_since,
        last_p95_ms,
        reference_p95_ms,
        initial_live_size,
        **kwargs,
    ):
        if window == 0:
            return MethodDecision(False, "initial")
        growth = state.live_size / max(initial_live_size, 1)
        scan_multiplier = min(1.8, max(1.0, growth))
        structural = (
            state.size_cv >= 0.45
            or state.size_max_ratio >= 3.5
            or state.residual_ratio >= 1.18
            or state.centroid_drift_p95 >= 0.30
        )
        latency_due = (
            last_p95_ms is not None
            and reference_p95_ms > 0
            and last_p95_ms / reference_p95_ms >= 1.08
        )
        can_write = updates > 0 or updates_since > 0
        if (
            can_write
            and (structural or latency_due)
            and state.update_topk_share
            >= max(0.10, 8.0 / max(state.nlist, 1))
            and self.budget_s > 0
            and window % self.period == 0
        ):
            return MethodDecision(
                True, "arbitrate_repair", nprobe_multiplier=scan_multiplier
            )
        return MethodDecision(
            False, "arbitrate_scan", nprobe_multiplier=scan_multiplier
        )


def build_methods(
    names: list[str],
    *,
    clock_period: int,
    max_partition_size: int,
    min_partition_size: int,
    shift_budget_fraction: float,
) -> dict[str, MaintenanceMethod]:
    available: dict[str, MaintenanceMethod] = {
        "Frozen": Frozen(),
        "PeriodicFull": PeriodicFull(period=clock_period),
        "PeriodicLocal": PeriodicLocal(period=clock_period),
        "DeDrift": DeDriftSplit(),
        "SPFresh-LIRE": SPFreshLIRE(
            max_size=max_partition_size, min_size=min_partition_size
        ),
        "Ada-IVF": AdaIvf(),
        "Quake-Cost": QuakeCost(),
        "GrowthScan": GrowthScan(),
        "SHIFT": ShiftPolicy(write_threshold=10_000, period=1),
        "SHIFT-Budget": ShiftPolicy(
            write_threshold=10_000,
            period=1,
            budget_fraction=shift_budget_fraction,
            initial_budget_s=2.0,
        ),
        "SHIFT-Arbitrate": ShiftArbitrate(write_threshold=10_000, period=1),
    }
    missing = [name for name in names if name not in available]
    if missing:
        raise ValueError(f"unknown methods: {missing}")
    return {name: available[name] for name in names}
