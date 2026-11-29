from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .ivf import DynamicIVF, IndexState, MaintenanceResult


@dataclass
class MethodDecision:
    maintain: bool
    reason: str
    nprobe_multiplier: float = 1.0
    adaptive_prune: bool = False


class MaintenanceMethod:
    name = "base"
    requires_monitoring = False
    adaptive_prune = False
    prune_quantile = 1.0
    aps_target: float | None = None
    recall_control = False
    recall_target = 0.90
    recall_monitor_source = "validation"
    recall_control_period = 1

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


class QuakeRefine(MaintenanceMethod):
    """Quake cost-model split with the paper's neighborhood refinement."""

    name = "Quake-Refine"
    requires_monitoring = True

    def decide(self, backend, state, *, window, updates, **kwargs):
        due = window > 0 and updates > 0
        return MethodDecision(due, "refined_cost_split" if due else "not_due")

    def maintain(self, backend, state):
        return backend.quake_refined_split(max_actions=1, neighbors=8)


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


class GrowthScanAPS(GrowthScan):
    """Growth-scaled scan with exact centroid-radius early termination."""

    name = "GrowthScan-APS"
    adaptive_prune = True


class GrowthScanAPS50(GrowthScan):
    name = "GrowthScan-APS50"
    adaptive_prune = True
    prune_quantile = 0.50


class GrowthScanAPS75(GrowthScan):
    name = "GrowthScan-APS75"
    adaptive_prune = True
    prune_quantile = 0.75


class GrowthScanAPS90(GrowthScan):
    name = "GrowthScan-APS90"
    adaptive_prune = True
    prune_quantile = 0.90


class GrowthScanGeometricAPS(GrowthScan):
    name = "GrowthScan-GeometricAPS"
    aps_target = 0.90


class GrowthScanGeometricAPS97(GrowthScan):
    name = "GrowthScan-GeometricAPS97"
    aps_target = 0.97


class GrowthScanGeometricAPS99(GrowthScan):
    name = "GrowthScan-GeometricAPS99"
    aps_target = 0.99


class GrowthScanGeometricAPS995(GrowthScan):
    name = "GrowthScan-GeometricAPS995"
    aps_target = 0.995


class GrowthScanGeometricAPS100(GrowthScan):
    name = "GrowthScan-GeometricAPS100"
    aps_target = 1.0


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


class ShiftSplit(ShiftPolicy):
    """Growth-aware scan plus Quake-refined hot-list splits under a budget."""

    name = "SHIFT-Split"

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
        coverage_floor = max(0.10, 8.0 / max(state.nlist, 1))
        structural = (
            state.size_cv >= 0.40
            or state.size_max_ratio >= 3.0
            or state.residual_ratio >= 1.12
        )
        latency_due = (
            last_p95_ms is not None
            and reference_p95_ms > 0
            and last_p95_ms / reference_p95_ms >= 1.04
        )
        if (
            (updates > 0 or updates_since > 0)
            and state.update_topk_share >= coverage_floor
            and (structural or latency_due)
            and self.budget_s > 0
        ):
            return MethodDecision(
                True, "budgeted_refined_split", nprobe_multiplier=scan_multiplier
            )
        return MethodDecision(
            False, "scan_only", nprobe_multiplier=scan_multiplier
        )

    def maintain(self, backend, state):
        before_budget = self.budget_s
        result = backend.quake_refined_split(max_actions=1, neighbors=8)
        if result.vectors_moved > 0:
            observed = result.cpu_s / result.vectors_moved
            self.cost_per_vector = 0.7 * self.cost_per_vector + 0.3 * observed
        if self.budget_fraction is not None:
            self.budget_s = max(0.0, before_budget - result.cpu_s)
        return result


class ShiftHybrid(ShiftPolicy):
    """Two-action controller: scan on growth, repair on concentrated churn."""

    name = "SHIFT-Hybrid"

    def __init__(self, **kwargs):
        super().__init__(budget_fraction=0.15, initial_budget_s=1.0, **kwargs)
        self.last_action = "scan"

    def reset(self):
        super().reset()
        self.last_action = "scan"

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
            self.last_action = "scan"
            return MethodDecision(False, "initial")
        growth = state.live_size / max(initial_live_size, 1)
        scan_multiplier = min(1.8, max(1.0, growth))
        coverage_floor = max(0.10, 8.0 / max(state.nlist, 1))
        structural = (
            state.size_cv >= 0.40
            or state.size_max_ratio >= 3.0
            or state.residual_ratio >= 1.12
        )
        latency_due = (
            last_p95_ms is not None
            and reference_p95_ms > 0
            and last_p95_ms / reference_p95_ms >= 1.04
        )
        concentrated = state.update_topk_share >= coverage_floor
        can_write = updates > 0 or updates_since > 0
        if not (can_write and concentrated and (structural or latency_due)):
            self.last_action = "scan"
            return MethodDecision(
                False, "diffuse_or_stable_scan", nprobe_multiplier=scan_multiplier
            )
        if self.budget_s <= 0:
            self.last_action = "scan"
            return MethodDecision(
                False, "budget_empty_scan", nprobe_multiplier=scan_multiplier
            )
        if growth > 1.03 and (latency_due or state.size_max_ratio >= 3.0):
            self.last_action = "split"
            return MethodDecision(
                True, "growth_refined_split", nprobe_multiplier=scan_multiplier
            )
        self.last_action = "repair"
        return MethodDecision(
            True, "concentrated_local_repair", nprobe_multiplier=scan_multiplier
        )

    def maintain(self, backend, state):
        before_budget = self.budget_s
        if self.last_action == "split":
            result = backend.quake_refined_split(max_actions=1, neighbors=8)
        else:
            result = backend.shift_repair(max_actions=2, neighbors=4)
        if result.vectors_moved > 0:
            observed = result.cpu_s / result.vectors_moved
            self.cost_per_vector = 0.7 * self.cost_per_vector + 0.3 * observed
        if self.budget_fraction is not None:
            self.budget_s = max(0.0, before_budget - result.cpu_s)
        return result


class ShiftBudgetAPS(ShiftPolicy):
    name = "SHIFT-Budget-APS"
    adaptive_prune = True

    def __init__(self, **kwargs):
        super().__init__(
            budget_fraction=kwargs.pop("budget_fraction", 0.15),
            initial_budget_s=kwargs.pop("initial_budget_s", 2.0),
            **kwargs,
        )


class ShiftHybridAPS(ShiftHybrid):
    name = "SHIFT-Hybrid-APS"
    adaptive_prune = True


class ShiftRouter(ShiftHybrid):
    """Three-way controller: scan, refined split, or local repair.

    The routing rule is derived from the three-benchmark diagnosis:
    - diffuse writes -> scan only;
    - stable live size -> local repair;
    - growing live size with high query drift -> scan;
    - growing live size with moderate drift and high partition imbalance ->
      refined split.
    These are causal signals available before the current query batch.
    """

    name = "SHIFT-Router"
    max_scan_multiplier = 1.8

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
            self.last_action = "scan"
            return MethodDecision(False, "initial")
        growth = state.live_size / max(initial_live_size, 1)
        scan_multiplier = min(self.max_scan_multiplier, max(1.0, growth))
        coverage_floor = max(0.10, 8.0 / max(state.nlist, 1))
        structural = (
            state.size_cv >= 0.35
            or state.size_max_ratio >= 2.8
            or state.residual_ratio >= 1.10
            or state.centroid_drift_p95 >= 0.18
        )
        latency_due = (
            last_p95_ms is not None
            and reference_p95_ms > 0
            and last_p95_ms / reference_p95_ms >= 1.04
        )
        can_write = updates > 0 or updates_since > 0
        if (
            not can_write
            or state.update_topk_share < coverage_floor
            or not (structural or latency_due)
            or self.budget_s <= 0
        ):
            self.last_action = "scan"
            return MethodDecision(
                False, "router_scan", nprobe_multiplier=scan_multiplier
            )
        if growth <= 1.03:
            self.last_action = "repair"
            return MethodDecision(
                True, "router_stable_repair", nprobe_multiplier=scan_multiplier
            )
        if state.query_shift >= 0.30:
            self.last_action = "scan"
            return MethodDecision(
                False, "router_high_query_shift_scan", nprobe_multiplier=scan_multiplier
            )
        if state.size_cv >= 0.32:
            self.last_action = "split"
            return MethodDecision(
                True, "router_growth_split", nprobe_multiplier=scan_multiplier
            )
        self.last_action = "scan"
        return MethodDecision(
            False, "router_balanced_growth_scan", nprobe_multiplier=scan_multiplier
        )


class ShiftRouterGeometricAPS(ShiftRouter):
    name = "SHIFT-Router-GeometricAPS"
    aps_target = 0.90


class ShiftRouterGeometricAPS97(ShiftRouter):
    name = "SHIFT-Router-GeometricAPS97"
    aps_target = 0.97


class ShiftRouterGeometricAPS99(ShiftRouter):
    name = "SHIFT-Router-GeometricAPS99"
    aps_target = 0.99


class ShiftRouterGeometricAPS995(ShiftRouter):
    name = "SHIFT-Router-GeometricAPS995"
    aps_target = 0.995


class ShiftRouterCap15(ShiftRouter):
    name = "SHIFT-Router-Cap15"
    max_scan_multiplier = 1.5


class ShiftRouterRecall(ShiftRouter):
    name = "SHIFT-Router-Recall"
    recall_control = True
    recall_target = 0.90


class ShiftRouterRecallOnline(ShiftRouter):
    name = "SHIFT-Router-RecallOnline"
    recall_control = True
    recall_target = 0.90
    recall_monitor_source = "online"


class ShiftRouterRecallOnline88(ShiftRouter):
    name = "SHIFT-Router-RecallOnline88"
    recall_control = True
    recall_target = 0.88
    recall_monitor_source = "online"


class ShiftRouterRecallOnlineP3(ShiftRouter):
    name = "SHIFT-Router-RecallOnlineP3"
    recall_control = True
    recall_target = 0.90
    recall_monitor_source = "online"
    recall_control_period = 3


class ShiftRouterRecallOnlineP3_88(ShiftRouter):
    name = "SHIFT-Router-RecallOnlineP3-88"
    recall_control = True
    recall_target = 0.88
    recall_monitor_source = "online"
    recall_control_period = 3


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
        "Quake-Refine": QuakeRefine(),
        "GrowthScan": GrowthScan(),
        "GrowthScan-APS": GrowthScanAPS(),
        "GrowthScan-APS50": GrowthScanAPS50(),
        "GrowthScan-APS75": GrowthScanAPS75(),
        "GrowthScan-APS90": GrowthScanAPS90(),
        "GrowthScan-GeometricAPS": GrowthScanGeometricAPS(),
        "GrowthScan-GeometricAPS97": GrowthScanGeometricAPS97(),
        "GrowthScan-GeometricAPS99": GrowthScanGeometricAPS99(),
        "GrowthScan-GeometricAPS995": GrowthScanGeometricAPS995(),
        "GrowthScan-GeometricAPS100": GrowthScanGeometricAPS100(),
        "SHIFT": ShiftPolicy(write_threshold=10_000, period=1),
        "SHIFT-Budget": ShiftPolicy(
            write_threshold=10_000,
            period=1,
            budget_fraction=shift_budget_fraction,
            initial_budget_s=2.0,
        ),
        "SHIFT-Arbitrate": ShiftArbitrate(write_threshold=10_000, period=1),
        "SHIFT-Split": ShiftSplit(
            write_threshold=10_000,
            period=1,
            budget_fraction=shift_budget_fraction,
            initial_budget_s=1.0,
        ),
        "SHIFT-Hybrid": ShiftHybrid(write_threshold=10_000, period=1),
        "SHIFT-Budget-APS": ShiftBudgetAPS(
            write_threshold=10_000,
            period=1,
            budget_fraction=shift_budget_fraction,
        ),
        "SHIFT-Hybrid-APS": ShiftHybridAPS(write_threshold=10_000, period=1),
        "SHIFT-Router": ShiftRouter(write_threshold=10_000, period=1),
        "SHIFT-Router-GeometricAPS": ShiftRouterGeometricAPS(
            write_threshold=10_000, period=1
        ),
        "SHIFT-Router-GeometricAPS97": ShiftRouterGeometricAPS97(
            write_threshold=10_000, period=1
        ),
        "SHIFT-Router-GeometricAPS99": ShiftRouterGeometricAPS99(
            write_threshold=10_000, period=1
        ),
        "SHIFT-Router-GeometricAPS995": ShiftRouterGeometricAPS995(
            write_threshold=10_000, period=1
        ),
        "SHIFT-Router-Cap15": ShiftRouterCap15(write_threshold=10_000, period=1),
        "SHIFT-Router-Recall": ShiftRouterRecall(write_threshold=10_000, period=1),
        "SHIFT-Router-RecallOnline": ShiftRouterRecallOnline(
            write_threshold=10_000, period=1
        ),
        "SHIFT-Router-RecallOnline88": ShiftRouterRecallOnline88(
            write_threshold=10_000, period=1
        ),
        "SHIFT-Router-RecallOnlineP3": ShiftRouterRecallOnlineP3(
            write_threshold=10_000, period=1
        ),
        "SHIFT-Router-RecallOnlineP3-88": ShiftRouterRecallOnlineP3_88(
            write_threshold=10_000, period=1
        ),
    }
    missing = [name for name in names if name not in available]
    if missing:
        raise ValueError(f"unknown methods: {missing}")
    return {name: available[name] for name in names}
