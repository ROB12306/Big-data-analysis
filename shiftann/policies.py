from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PolicyContext:
    window: int
    base_probe: int
    max_probe: int
    nlist: int
    risk: float | None
    probe_gap: float | None
    extra_probe_cpu_per_query: float | None
    since_maintenance: int
    reference_p95_ms: float
    last_online_p95_ms: float | None
    global_growth: float
    updates_since_call: int = 0


@dataclass
class Decision:
    nprobe: int
    maintain: bool
    reason: str


class Policy:
    name = "base"

    def decide(self, context: PolicyContext) -> Decision:
        raise NotImplementedError


class Frozen(Policy):
    name = "Frozen"

    def decide(self, context: PolicyContext) -> Decision:
        return Decision(context.base_probe, False, "frozen")


class Clock(Policy):
    name = "Clock"

    def __init__(self, period: int):
        self.period = int(period)

    def decide(self, context: PolicyContext) -> Decision:
        due = context.window > 0 and context.window % self.period == 0
        return Decision(context.base_probe, due, "periodic" if due else "not_due")


class ScanOnly(Policy):
    name = "ScanOnly"

    def __init__(self, multiplier: float = 2.0):
        self.multiplier = float(multiplier)

    def decide(self, context: PolicyContext) -> Decision:
        probe = min(context.nlist, max(context.base_probe, int(round(context.base_probe * self.multiplier))))
        return Decision(probe, False, "scan")


class UpdateGate(Policy):
    name = "UpdateGate"

    def __init__(self, threshold: int = 20_000, period: int = 4):
        self.threshold = threshold
        self.period = period

    def decide(self, context: PolicyContext) -> Decision:
        if context.window == 0 or context.window % self.period != 0:
            return Decision(context.base_probe, False, "initial")
        due = context.updates_since_call >= self.threshold
        return Decision(context.base_probe, due, "updates_high" if due else "updates_low")


class ShiftMaint(Policy):
    name = "SHIFT-Maint"

    def __init__(
        self,
        risk_threshold: float = 0.01,
        growth_threshold: float = 0.01,
        period: int = 4,
    ):
        self.risk_threshold = risk_threshold
        self.growth_threshold = growth_threshold
        self.period = period

    def decide(self, context: PolicyContext) -> Decision:
        if context.window == 0 or context.window % self.period != 0:
            return Decision(context.base_probe, False, "initial")
        risk = context.risk or 0.0
        changed = (
            risk >= self.risk_threshold
            or context.global_growth >= self.growth_threshold
        )
        return Decision(context.base_probe, changed, "change_gate" if changed else "skip")


class ShiftArbitrate(Policy):
    """Change-point activation followed by bounded periodic repair.

    The monitor looks for a joint latency and structural-risk shift. Once
    activated, maintenance runs on a fixed cooldown until latency returns below
    the reference for two consecutive windows.
    """

    name = "SHIFT-Arbitrate"

    def __init__(
        self,
        risk_threshold: float = 0.005,
        latency_ratio: float = 1.02,
        scan_gap_threshold: float = 0.07,
        period: int = 4,
    ):
        self.risk_threshold = risk_threshold
        self.latency_ratio = latency_ratio
        self.scan_gap_threshold = scan_gap_threshold
        self.period = period

    def decide(self, context: PolicyContext) -> Decision:
        if context.window == 0 or context.window % self.period != 0:
            return Decision(context.base_probe, False, "initial")
        risk = context.risk or 0.0
        gap = context.probe_gap or 0.0
        last_p95 = context.last_online_p95_ms
        ratio = (
            last_p95 / context.reference_p95_ms
            if last_p95 is not None and context.reference_p95_ms > 0
            else 0.0
        )
        changed = (
            risk >= self.risk_threshold
            or context.global_growth >= 0.01
        )
        if not changed:
            return Decision(context.base_probe, False, "skip")
        if ratio >= self.latency_ratio or risk >= 0.1:
            return Decision(context.base_probe, True, "maintain_high_value")
        if gap >= self.scan_gap_threshold:
            probe = min(context.nlist, context.base_probe * 2)
            return Decision(probe, False, "scan_for_recall")
        return Decision(context.base_probe, False, "skip")

