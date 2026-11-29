from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def load_run(run_dir: str | Path) -> pd.DataFrame:
    frame = pd.read_csv(Path(run_dir) / "window_records.csv")
    required = {
        "scenario",
        "stream_seed",
        "stream_hash",
        "method",
        "window",
        "eval_recall",
        "eval_p95_ms",
        "online_cpu_s",
        "monitor_cpu_s",
        "probe_cpu_s",
        "maintenance_cpu_s",
        "maintenance_called",
    }
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"missing columns: {sorted(missing)}")
    return frame


def add_derived(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    frozen = out[out.method == "Frozen"][
        ["scenario", "stream_seed", "window", "online_cpu_s"]
    ].rename(columns={"online_cpu_s": "frozen_online_cpu_s"})
    out = out.merge(frozen, on=["scenario", "stream_seed", "window"], how="left")
    out["overhead_cpu_s"] = (
        out["monitor_cpu_s"]
        + out["probe_cpu_s"]
        + out["maintenance_cpu_s"]
        + (out["online_cpu_s"] - out["frozen_online_cpu_s"]).clip(lower=0.0)
    )
    out["total_cpu_s"] = (
        out["online_cpu_s"]
        + out["monitor_cpu_s"]
        + out["probe_cpu_s"]
        + out["maintenance_cpu_s"]
    )
    initial = out[out.window == 0][
        ["scenario", "stream_seed", "eval_p95_ms"]
    ].drop_duplicates(["scenario", "stream_seed"]).rename(
        columns={"eval_p95_ms": "initial_eval_p95_ms"}
    )
    out = out.merge(initial, on=["scenario", "stream_seed"], how="left")
    out["latency_limit_ms"] = 1.2 * out["initial_eval_p95_ms"]
    out["recall_slo_violation"] = (out["eval_recall"] < 0.90).astype(int)
    out["latency_slo_violation"] = (
        out["eval_p95_ms"] > out["latency_limit_ms"]
    ).astype(int)
    out["slo_violation"] = out[["recall_slo_violation", "latency_slo_violation"]].max(
        axis=1
    )
    out["recall_shortfall_pp"] = 100.0 * np.maximum(0.0, 0.90 - out["eval_recall"])
    return out


def summarize(frame: pd.DataFrame) -> pd.DataFrame:
    dynamic = frame[frame.window > 0]
    return (
        dynamic.groupby(["scenario", "method"], as_index=False)
        .agg(
            windows=("window", "size"),
            recall_mean=("eval_recall", "mean"),
            recall_min=("eval_recall", "min"),
            recall_shortfall_pp=("recall_shortfall_pp", "sum"),
            p95_median_ms=("eval_p95_ms", "median"),
            p95_max_ms=("eval_p95_ms", "max"),
            slo_rate=("slo_violation", "mean"),
            monitor_cpu_s=("monitor_cpu_s", "sum"),
            probe_cpu_s=("probe_cpu_s", "sum"),
            maintenance_cpu_s=("maintenance_cpu_s", "sum"),
            online_cpu_s=("online_cpu_s", "sum"),
            overhead_cpu_s=("overhead_cpu_s", "sum"),
            total_cpu_s=("total_cpu_s", "sum"),
            maintenance_calls=("maintenance_called", "sum"),
        )
        .sort_values(["scenario", "method"])
    )


def paired_to_frozen(frame: pd.DataFrame) -> pd.DataFrame:
    keys = ["scenario", "stream_seed", "window"]
    base = frame[frame.method == "Frozen"][
        keys
        + [
            "eval_recall",
            "eval_p95_ms",
            "recall_shortfall_pp",
            "slo_violation",
            "total_cpu_s",
        ]
    ].rename(
        columns={
            "eval_recall": "frozen_recall",
            "eval_p95_ms": "frozen_p95_ms",
            "recall_shortfall_pp": "frozen_shortfall_pp",
            "slo_violation": "frozen_slo",
            "total_cpu_s": "frozen_total_cpu_s",
        }
    )
    out = frame[frame.method != "Frozen"].merge(base, on=keys, how="inner")
    out["recall_delta_pp"] = 100.0 * (out["eval_recall"] - out["frozen_recall"])
    out["p95_delta_pct"] = 100.0 * (
        out["eval_p95_ms"] / out["frozen_p95_ms"].replace(0, np.nan) - 1.0
    )
    out["shortfall_delta_pp"] = out["recall_shortfall_pp"] - out["frozen_shortfall_pp"]
    out["slo_delta"] = out["slo_violation"] - out["frozen_slo"]
    out["extra_total_cpu_s"] = out["total_cpu_s"] - out["frozen_total_cpu_s"]
    return out


def make_figures(frame: pd.DataFrame, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    colors = {
        "Frozen": "#687789",
        "Clock": "#C28A39",
        "ScanOnly": "#457BA7",
        "SHIFT-Maint": "#9B5A76",
        "SHIFT-Arbitrate": "#17836D",
    }
    for scenario, group in frame.groupby("scenario"):
        fig, ax = plt.subplots(figsize=(9, 4.2))
        for method, part in group.groupby("method"):
            curve = part.groupby("window").eval_recall.median() * 100.0
            ax.plot(
                curve.index,
                curve.values,
                marker="o",
                ms=3,
                label=method,
                color=colors.get(method),
            )
        ax.axhline(90.0, color="gray", ls="--", lw=0.8)
        ax.set(xlabel="Window", ylabel="Held-out panel Recall@10 (%)", title=scenario)
        ax.grid(alpha=0.2)
        ax.legend(fontsize=8, ncol=2)
        fig.tight_layout()
        fig.savefig(out_dir / f"{scenario}_recall.png", dpi=180)
        plt.close(fig)
        fig, ax = plt.subplots(figsize=(9, 4.2))
        for method, part in group.groupby("method"):
            curve = part.groupby("window").eval_p95_ms.median()
            ax.plot(
                curve.index,
                curve.values,
                marker="o",
                ms=3,
                label=method,
                color=colors.get(method),
            )
        ax.set(xlabel="Window", ylabel="Held-out p95 latency (ms)", title=scenario)
        ax.grid(alpha=0.2)
        ax.legend(fontsize=8, ncol=2)
        fig.tight_layout()
        fig.savefig(out_dir / f"{scenario}_p95.png", dpi=180)
        plt.close(fig)

    summary = summarize(frame)
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for method, part in summary.groupby("method"):
        ax.scatter(part["overhead_cpu_s"], part["recall_shortfall_pp"], label=method, s=45)
    ax.set(xlabel="Scheduler + extra-scan CPU (s)", ylabel="Recall shortfall (pp-windows)")
    ax.grid(alpha=0.2)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / "cost_quality.png", dpi=180)
    plt.close(fig)


def analyze(run_dir: str | Path) -> Path:
    run_dir = Path(run_dir)
    frame = add_derived(load_run(run_dir))
    out_dir = run_dir / "analysis"
    out_dir.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out_dir / "window_records_derived.csv", index=False)
    summary = summarize(frame)
    summary.to_csv(out_dir / "summary.csv", index=False)
    paired = paired_to_frozen(frame)
    paired.to_csv(out_dir / "paired_to_frozen.csv", index=False)
    paired_summary = (
        paired.groupby(["scenario", "method"], as_index=False)
        .agg(
            recall_delta_pp=("recall_delta_pp", "mean"),
            recall_delta_min_pp=("recall_delta_pp", "min"),
            p95_delta_pct=("p95_delta_pct", "median"),
            shortfall_delta_pp=("shortfall_delta_pp", "sum"),
            slo_delta=("slo_delta", "sum"),
            extra_cpu_s=("extra_total_cpu_s", "sum"),
        )
        .sort_values(["scenario", "method"])
    )
    paired_summary.to_csv(out_dir / "paired_summary.csv", index=False)
    make_figures(frame, out_dir / "figures")
    status = {
        "run": run_dir.name,
        "scenarios": sorted(frame.scenario.unique().tolist()),
        "methods": sorted(frame.method.unique().tolist()),
        "records": len(frame),
        "streams": int(frame.groupby(["scenario", "stream_seed"]).ngroups),
    }
    (out_dir / "status.json").write_text(json.dumps(status, indent=2))
    return out_dir

