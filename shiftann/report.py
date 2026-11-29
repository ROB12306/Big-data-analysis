from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .analyze import add_derived, load_run


def combine_runs(run_dirs: list[str | Path]) -> pd.DataFrame:
    frames = [add_derived(load_run(path)) for path in run_dirs]
    return pd.concat(frames, ignore_index=True)


def seed_summary(frame: pd.DataFrame) -> pd.DataFrame:
    dynamic = frame[frame.window > 0]
    rows = []
    for (scenario, seed, method), group in dynamic.groupby(
        ["scenario", "stream_seed", "method"]
    ):
        initial_p95 = float(
            frame[
                (frame.scenario == scenario)
                & (frame.stream_seed == seed)
                & (frame.window == 0)
            ].eval_p95_ms.iloc[0]
        )
        rows.append(
            {
                "scenario": scenario,
                "seed": int(seed),
                "method": method,
                "recall_mean": float(group.eval_recall.mean()),
                "recall_min": float(group.eval_recall.min()),
                "p95_median_ms": float(group.eval_p95_ms.median()),
                "p95_max_ms": float(group.eval_p95_ms.max()),
                "p95_increase_max_pct": 100.0 * (group.eval_p95_ms.max() / initial_p95 - 1.0),
                "calls": int(group.maintenance_called.sum()),
                "maintenance_cpu_s": float(group.maintenance_cpu_s.sum()),
                "monitor_cpu_s": float(group.monitor_cpu_s.sum()),
                "probe_cpu_s": float(group.probe_cpu_s.sum()),
                "online_cpu_s": float(group.online_cpu_s.sum()),
                "overhead_cpu_s": float(group.overhead_cpu_s.sum()),
                "slo_rate": float(group.slo_violation.mean()),
                "recall_shortfall_pp": float(group.recall_shortfall_pp.sum()),
            }
        )
    return pd.DataFrame(rows)


def aggregate_seeds(seed_table: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (scenario, method), group in seed_table.groupby(["scenario", "method"]):
        rows.append(
            {
                "scenario": scenario,
                "method": method,
                "seeds": len(group),
                "recall_median": group.recall_mean.median(),
                "recall_min": group.recall_mean.min(),
                "recall_max": group.recall_mean.max(),
                "p95_median": group.p95_median_ms.median(),
                "p95_max_median": group.p95_max_ms.median(),
                "calls_median": group.calls.median(),
                "overhead_median_s": group.overhead_cpu_s.median(),
                "slo_rate_median": group.slo_rate.median(),
            }
        )
    return pd.DataFrame(rows)


def paired_clock(seed_table: pd.DataFrame) -> pd.DataFrame:
    base = seed_table[seed_table.method == "Clock"].drop(columns="method")
    out = seed_table[seed_table.method != "Clock"].merge(
        base, on=["scenario", "seed"], suffixes=("", "_clock")
    )
    out["recall_delta_pp"] = 100.0 * (out.recall_mean - out.recall_mean_clock)
    out["p95_delta_pct"] = 100.0 * (
        out.p95_median_ms / out.p95_median_ms_clock.replace(0, np.nan) - 1.0
    )
    out["overhead_delta_s"] = out.overhead_cpu_s - out.overhead_cpu_s_clock
    out["calls_delta"] = out.calls - out.calls_clock
    out["slo_delta"] = out.slo_rate - out.slo_rate_clock
    return out


def make_report(run_dirs: list[str | Path], out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    frames = combine_runs(run_dirs)
    frames.to_csv(out / "combined_windows.csv", index=False)
    seeds = seed_summary(frames)
    seeds.to_csv(out / "seed_summary.csv", index=False)
    aggregate = aggregate_seeds(seeds)
    aggregate.to_csv(out / "aggregate_summary.csv", index=False)
    paired = paired_clock(seeds)
    paired.to_csv(out / "paired_vs_clock.csv", index=False)
    paired_agg = (
        paired.groupby(["scenario", "method"], as_index=False)
        .agg(
            seeds=("seed", "size"),
            recall_delta_pp_median=("recall_delta_pp", "median"),
            p95_delta_pct_median=("p95_delta_pct", "median"),
            overhead_delta_s_median=("overhead_delta_s", "median"),
            calls_delta_median=("calls_delta", "median"),
            slo_delta_median=("slo_delta", "median"),
        )
        .sort_values(["scenario", "method"])
    )
    paired_agg.to_csv(out / "paired_vs_clock_summary.csv", index=False)

    figures = out / "figures"
    figures.mkdir(exist_ok=True)
    colors = {
        "Frozen": "#687789",
        "Clock": "#C28A39",
        "ScanOnly": "#457BA7",
        "SHIFT-Maint": "#17836D",
        "SHIFT-Arbitrate": "#9B5A76",
    }
    for scenario in sorted(frames.scenario.unique()):
        part = frames[frames.scenario == scenario]
        for metric, ylabel, filename in [
            ("eval_recall", "Recall@10", "recall"),
            ("eval_p95_ms", "p95 latency (ms)", "p95"),
        ]:
            fig, ax = plt.subplots(figsize=(8, 4.2))
            for method, group in part.groupby("method"):
                curve = group.groupby("window")[metric].median()
                if metric == "eval_recall":
                    curve = curve * 100.0
                ax.plot(
                    curve.index,
                    curve.values,
                    marker="o",
                    ms=3,
                    label=method,
                    color=colors.get(method),
                )
            if metric == "eval_recall":
                ax.axhline(90.0, color="gray", ls="--", lw=0.8)
            ax.set(xlabel="Window", ylabel=ylabel, title=scenario)
            ax.grid(alpha=0.2)
            ax.legend(fontsize=8, ncol=2)
            fig.tight_layout()
            fig.savefig(figures / f"{scenario}_{filename}.png", dpi=200)
            plt.close(fig)

    lines = [
        "# SHIFT-ANN results snapshot",
        "",
        f"Runs: {', '.join(str(Path(path).name) for path in run_dirs)}",
        "",
        "## Seed-level results",
        "",
        seeds.round(4).to_markdown(index=False),
        "",
        "## Aggregate",
        "",
        aggregate.round(4).to_markdown(index=False),
        "",
        "## Paired against Clock",
        "",
        paired_agg.round(4).to_markdown(index=False),
        "",
    ]
    (out / "RESULTS.md").write_text("\n".join(lines))
    return out

