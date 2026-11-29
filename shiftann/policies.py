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


class ShiftMaint(Policy):
    name = "SHIFT-Maint"

    def __init__(self, risk_threshold: float = 0.01, cooldown: int = 2):
        self.risk_threshold = risk_threshold
        self.cooldown = cooldown

    def decide(self, context: PolicyContext) -> Decision:
        if context.window == 0:
            return Decision(context.base_probe, False, "initial")
        risk = context.risk or 0.0
        due = risk >= self.risk_threshold and context.since_maintenance >= self.cooldown
        return Decision(
            context.base_probe,
            due,
            "risk_high" if due else "risk_low",
        )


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
        cooldown: int = 4,
    ):
        self.risk_threshold = risk_threshold
        self.latency_ratio = latency_ratio
        self.scan_gap_threshold = scan_gap_threshold
        self.cooldown = cooldown
        self.activated = False
        self.calm_windows = 0

    def decide(self, context: PolicyContext) -> Decision:
        if context.window == 0:
            return Decision(context.base_probe, False, "initial")
        risk = context.risk or 0.0
        gap = context.probe_gap or 0.0
        last_p95 = context.last_online_p95_ms
        ratio = (
            last_p95 / context.reference_p95_ms
            if last_p95 is not None and context.reference_p95_ms > 0
            else 0.0
        )
        if not self.activated and risk >= self.risk_threshold:
            if ratio >= self.latency_ratio:
                self.activated = True
                self.calm_windows = 0
            elif gap >= self.scan_gap_threshold:
                probe = min(context.nlist, context.base_probe * 2)
                return Decision(probe, False, "scan_for_recall")
        if self.activated and ratio < 1.0:
            self.calm_windows += 1
        else:
            self.calm_windows = 0
        if self.activated and self.calm_windows >= 2:
            self.activated = False
        maintain = self.activated and context.since_maintenance >= self.cooldown
        if maintain:
            return Decision(context.base_probe, True, "maintain_high_value")
        return Decision(context.base_probe, False, "skip")

