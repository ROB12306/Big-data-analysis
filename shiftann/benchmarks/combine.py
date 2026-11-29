from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import spearmanr


KEY_METHODS = [
    "Frozen",
    "PeriodicLocal",
    "PeriodicFull",
    "GrowthScan",
    "SHIFT",
    "SHIFT-Budget",
    "SHIFT-Arbitrate",
]
BASELINE_METHODS = ["DeDrift", "SPFresh-LIRE", "Ada-IVF", "Quake-Cost"]


def _load(path: str | Path) -> pd.DataFrame:
    frame = pd.read_csv(Path(path) / "window_records.csv")
    for column in (
        "update_topk_share",
        "update_hhi",
        "build_cpu_s",
        "build_wall_ms",
    ):
        if column not in frame:
            frame[column] = np.nan
    return frame


def combine(root: str | Path) -> pd.DataFrame:
    root = Path(root)
    frames = []

    def add(path, scenario, methods, timing_protocol):
        frame = _load(root / path)
        if "candor" in path:
            canonical = "CANDOR-Bench"
        elif "glove" in path:
            canonical = "GloVe-1.2M"
        else:
            canonical = "SIFT1M"
        frame = frame[
            (frame.scenario == scenario) & (frame.method.isin(methods))
        ].copy()
        frame["benchmark"] = canonical
        frame["timing_protocol"] = timing_protocol
        frame["source_run"] = path
        frames.append(frame)

    add(
        "sift",
        "S3",
        KEY_METHODS,
        "six-workers-four-threads",
    )
    add(
        "sift-s5-v2",
        "S5",
        KEY_METHODS,
        "six-workers-four-threads",
    )
    add(
        "sift-baselines-v2",
        "S3",
        BASELINE_METHODS,
        "six-workers-four-threads",
    )
    add(
        "sift-baselines-v2",
        "S5",
        BASELINE_METHODS,
        "six-workers-four-threads",
    )
    add(
        "glove",
        "S3",
        KEY_METHODS,
        "six-workers-four-threads",
    )
    add(
        "glove-s5-v2",
        "S5",
        KEY_METHODS,
        "six-workers-four-threads",
    )
    add(
        "glove-baselines-v2",
        "S3",
        BASELINE_METHODS,
        "six-workers-four-threads",
    )
    add(
        "glove-baselines-v2",
        "S5",
        BASELINE_METHODS,
        "six-workers-four-threads",
    )
    add(
        "candor-stable",
        "CANDOR",
        [
            "Frozen",
            "PeriodicLocal",
            "PeriodicFull",
            "GrowthScan",
            "SHIFT-Budget",
            "SHIFT-Arbitrate",
        ],
        "one-worker-eight-threads",
    )
    add(
        "candor-baselines-stable",
        "CANDOR",
        BASELINE_METHODS,
        "one-worker-eight-threads",
    )
    frame = pd.concat(frames, ignore_index=True)
    frame = frame.drop_duplicates(
        ["benchmark", "scenario", "workload_seed", "method", "window"]
    )
    return frame


def summarize(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    dynamic = frame[frame.window > 0].copy()
    seed = (
        dynamic.groupby(
            ["benchmark", "scenario", "workload_seed", "method", "timing_protocol"],
            as_index=False,
        )
        .agg(
            recall_mean=("recall", "mean"),
            recall_min=("recall", "min"),
            p95_median_ms=("online_p95_ms", "median"),
            p95_max_ms=("online_p95_ms", "max"),
            maintenance_cpu_s=("maintenance_cpu_s", "sum"),
            monitor_cpu_s=("monitor_cpu_s", "sum"),
            update_cpu_s=("update_cpu_s", "sum"),
            online_cpu_s=("online_cpu_s", "sum"),
            eval_cpu_s=("eval_cpu_s", "sum"),
            maintenance_calls=("maintenance_called", "sum"),
            global_rebuilds=("global_rebuild", "sum"),
            slo_rate=("slo_violation", "mean"),
            median_nprobe=("nprobe", "median"),
            median_nlist=("nlist", "median"),
            median_size_cv=("size_cv", "median"),
            median_update_topk=("update_topk_share", "median"),
        )
        .reset_index()
    )
    seed["serving_cpu_s"] = (
        seed.maintenance_cpu_s
        + seed.monitor_cpu_s
        + seed.update_cpu_s
        + seed.online_cpu_s
    )
    aggregate = (
        seed.groupby(
            ["benchmark", "scenario", "method", "timing_protocol"],
            as_index=False,
        )
        .agg(
            seeds=("workload_seed", "nunique"),
            recall_median=("recall_mean", "median"),
            recall_min=("recall_min", "min"),
            p95_median=("p95_median_ms", "median"),
            p95_max_median=("p95_max_ms", "median"),
            maintenance_cpu_s=("maintenance_cpu_s", "median"),
            monitor_cpu_s=("monitor_cpu_s", "median"),
            serving_cpu_s=("serving_cpu_s", "median"),
            calls=("maintenance_calls", "median"),
            global_rebuilds=("global_rebuilds", "median"),
            slo_rate=("slo_rate", "median"),
            nprobe=("median_nprobe", "median"),
            nlist=("median_nlist", "median"),
            size_cv=("median_size_cv", "median"),
            update_topk_share=("median_update_topk", "median"),
        )
        .sort_values(["benchmark", "scenario", "method"])
    )
    return seed, aggregate


def paired(seed: pd.DataFrame) -> pd.DataFrame:
    frozen = seed[seed.method == "Frozen"][
        [
            "benchmark",
            "scenario",
            "workload_seed",
            "recall_mean",
            "p95_median_ms",
            "serving_cpu_s",
            "timing_protocol",
        ]
    ].rename(
        columns={
            "recall_mean": "frozen_recall",
            "p95_median_ms": "frozen_p95",
            "serving_cpu_s": "frozen_cpu",
        }
    )
    out = seed.merge(
        frozen, on=["benchmark", "scenario", "workload_seed"], how="left"
    )
    out = out[out.method != "Frozen"].copy()
    out["recall_delta_pp"] = 100.0 * (out.recall_mean - out.frozen_recall)
    comparable_timing = out.timing_protocol_x == out.timing_protocol_y
    out["p95_delta_pct"] = np.where(
        comparable_timing,
        100.0 * (out.p95_median_ms / out.frozen_p95.replace(0, np.nan) - 1.0),
        np.nan,
    )
    out["serving_cpu_delta_pct"] = 100.0 * (
        out.serving_cpu_s / out.frozen_cpu.replace(0, np.nan) - 1.0
    )
    out = out.rename(columns={"timing_protocol_x": "timing_protocol"}).drop(
        columns=["timing_protocol_y"]
    )
    return out


def prediction_analysis(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (benchmark, scenario, seed, method), group in frame[
        frame.window > 0
    ].groupby(["benchmark", "scenario", "workload_seed", "method"]):
        group = group.sort_values("window")
        if len(group) < 6:
            continue
        p95 = group.online_p95_ms.to_numpy(dtype=float)
        recall = group.recall.to_numpy(dtype=float)
        next_p95 = np.full(len(p95), np.nan)
        next_p95[:-1] = p95[1:] / np.maximum(p95[:-1], 1e-9) - 1.0
        next_recall = np.full(len(recall), np.nan)
        next_recall[:-1] = recall[1:] - recall[:-1]
        signals = {
            "risk": group.risk.to_numpy(dtype=float),
            "size_cv": group.size_cv.to_numpy(dtype=float),
            "residual_ratio": group.residual_ratio.to_numpy(dtype=float),
            "centroid_drift": group.centroid_drift_p95.to_numpy(dtype=float),
            "update_topk_share": group.update_topk_share.to_numpy(dtype=float),
            "query_shift": group.query_shift.to_numpy(dtype=float),
        }
        for name, values in signals.items():
            valid = np.isfinite(values) & np.isfinite(next_p95)
            rho_p95 = (
                float(spearmanr(values[valid], next_p95[valid]).statistic)
                if valid.sum() >= 5 and np.unique(values[valid]).size > 1
                else np.nan
            )
            valid_r = np.isfinite(values) & np.isfinite(next_recall)
            rho_recall = (
                float(spearmanr(values[valid_r], next_recall[valid_r]).statistic)
                if valid_r.sum() >= 5 and np.unique(values[valid_r]).size > 1
                else np.nan
            )
            rows.append(
                {
                    "benchmark": benchmark,
                    "scenario": scenario,
                    "seed": seed,
                    "method": method,
                    "signal": name,
                    "spearman_next_p95_change": rho_p95,
                    "spearman_next_recall_change": rho_recall,
                }
            )
    return pd.DataFrame(rows)


def maintenance_effect(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (benchmark, scenario, seed, method), group in frame.groupby(
        ["benchmark", "scenario", "workload_seed", "method"]
    ):
        group = group.sort_values("window").reset_index(drop=True)
        for index in range(len(group) - 1):
            current = group.iloc[index]
            following = group.iloc[index + 1]
            if not bool(current.maintenance_called):
                continue
            rows.append(
                {
                    "benchmark": benchmark,
                    "scenario": scenario,
                    "seed": seed,
                    "method": method,
                    "window": int(current.window),
                    "maintenance_cpu_s": float(current.maintenance_cpu_s),
                    "vectors_moved": int(current.vectors_moved),
                    "next_p95_ratio": float(
                        following.online_p95_ms
                        / max(current.online_p95_ms, 1e-9)
                    ),
                    "next_recall_delta_pp": 100.0
                    * float(following.recall - current.recall),
                }
            )
    return pd.DataFrame(rows)


def make_figures(frame: pd.DataFrame, aggregate: pd.DataFrame, out: Path) -> None:
    colors = {
        "Frozen": "#687789",
        "GrowthScan": "#457BA7",
        "PeriodicLocal": "#C28A39",
        "PeriodicFull": "#8A4F7D",
        "SHIFT": "#9B5A76",
        "SHIFT-Budget": "#17836D",
        "SHIFT-Arbitrate": "#2C6E49",
        "DeDrift": "#B56576",
        "SPFresh-LIRE": "#6D597A",
        "Ada-IVF": "#E07A5F",
        "Quake-Cost": "#3D405B",
    }
    figures = out / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    for stale in figures.glob("*.png"):
        stale.unlink()
    for (benchmark, scenario), group in frame.groupby(["benchmark", "scenario"]):
        for metric, ylabel, suffix in (
            ("recall", "Recall@10", "recall"),
            ("online_p95_ms", "p95 latency (ms)", "p95"),
        ):
            fig, ax = plt.subplots(figsize=(8.4, 4.3))
            plotted = group if metric == "recall" else group[group.window > 0]
            for method, part in plotted.groupby("method"):
                curve = part.groupby("window")[metric].median()
                if metric == "recall":
                    curve = curve * 100.0
                ax.plot(
                    curve.index,
                    curve.values,
                    marker="o",
                    ms=2.5,
                    lw=1.2,
                    label=method,
                    color=colors.get(method),
                )
            if metric == "recall":
                ax.axhline(90.0, color="gray", ls="--", lw=0.8)
            ax.set(
                xlabel="Checkpoint window",
                ylabel=ylabel,
                title=f"{benchmark} / {scenario}",
            )
            ax.grid(alpha=0.22)
            ax.legend(fontsize=7, ncol=2)
            fig.tight_layout()
            key = f"{benchmark}_{scenario}_{suffix}".replace(" ", "_")
            fig.savefig(figures / f"{key}.png", dpi=200)
            plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.4, 4.6))
    for (benchmark, scenario), group in aggregate.groupby(
        ["benchmark", "scenario"]
    ):
        for _, row in group.iterrows():
            ax.scatter(
                row.serving_cpu_s,
                row.recall_median,
                color=colors.get(row.method, "#777777"),
                marker="o",
                s=30,
            )
            ax.annotate(
                row.method,
                (row.serving_cpu_s, row.recall_median),
                fontsize=5,
                xytext=(2, 2),
                textcoords="offset points",
            )
    ax.set(
        xlabel="Serving CPU (s)",
        ylabel="Recall@10",
        title="Cost-quality frontier across all workloads",
    )
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(figures / "cost_quality_all.png", dpi=200)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(prog="shiftann-combine")
    parser.add_argument("--root", default="results/bench-v3")
    parser.add_argument("--out", default="reports/data/bench-v3")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    frame = combine(args.root)
    frame.to_csv(out / "combined_windows.csv", index=False)
    seed, aggregate = summarize(frame)
    seed.to_csv(out / "seed_summary.csv", index=False)
    aggregate.to_csv(out / "aggregate_summary.csv", index=False)
    paired_frame = paired(seed)
    paired_frame.to_csv(out / "paired_to_frozen.csv", index=False)
    paired_summary = (
        paired_frame.groupby(
            ["benchmark", "scenario", "method", "timing_protocol"],
            as_index=False,
        )
        .agg(
            seeds=("workload_seed", "nunique"),
            recall_delta_pp=("recall_delta_pp", "median"),
            p95_delta_pct=("p95_delta_pct", "median"),
            serving_cpu_delta_pct=("serving_cpu_delta_pct", "median"),
        )
        .sort_values(["benchmark", "scenario", "method"])
    )
    paired_summary.to_csv(out / "paired_summary.csv", index=False)
    prediction = prediction_analysis(frame)
    prediction.to_csv(out / "prediction_analysis.csv", index=False)
    effects = maintenance_effect(frame)
    effects.to_csv(out / "maintenance_effects.csv", index=False)
    if len(effects):
        effect_summary = (
            effects.groupby(["benchmark", "scenario", "method"], as_index=False)
            .agg(
                calls=("window", "size"),
                next_p95_improved_rate=("next_p95_ratio", lambda x: float((x < 1.0).mean())),
                next_p95_ratio_median=("next_p95_ratio", "median"),
                next_recall_delta_pp_median=("next_recall_delta_pp", "median"),
                maintenance_cpu_median_s=("maintenance_cpu_s", "median"),
            )
            .sort_values(["benchmark", "scenario", "method"])
        )
        effect_summary.to_csv(out / "maintenance_effect_summary.csv", index=False)
    make_figures(frame, aggregate, out)
    (out / "manifest.json").write_text(
        json.dumps(
            {
                "records": len(frame),
                "workloads": int(
                    frame.groupby(
                        ["benchmark", "scenario", "workload_seed"]
                    ).ngroups
                ),
                "methods": sorted(frame.method.unique().tolist()),
                "timing_protocols": sorted(
                    frame.timing_protocol.unique().tolist()
                ),
            },
            indent=2,
        )
    )
    print(out)


if __name__ == "__main__":
    main()
