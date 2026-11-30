from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "evidence"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def add(path: Path, label: str | None = None):
    if not path.exists():
        return None
    target = OUT / (label or path.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)
    return {"source": str(path.relative_to(ROOT)), "file": str(target.relative_to(OUT)), "sha256": sha256(target)}


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    manifest = []
    candidates = [
        (ROOT / "results/final-writegate2/window_records.csv", "final_test/window_records.csv"),
        (ROOT / "results/final-writegate2/summary.csv", "final_test/summary.csv"),
        (ROOT / "results/final-writegate2/status.json", "final_test/status.json"),
        (ROOT / "results/final-writegate2/config.yaml", "final_test/config.yaml"),
        (ROOT / "results/report-writegate2/RESULTS.md", "reports/final_test_results.md"),
        (ROOT / "results/report-writegate2/seed_summary.csv", "tables/final_seed_summary.csv"),
        (ROOT / "results/report-writegate2/aggregate_summary.csv", "tables/final_aggregate.csv"),
        (ROOT / "results/report-writegate2/paired_vs_clock.csv", "tables/final_paired.csv"),
        (ROOT / "results/clock-sweep-2/window_records.csv", "tables/clock_sweep_2.csv"),
        (ROOT / "results/clock-sweep-8/window_records.csv", "tables/clock_sweep_8.csv"),
        (ROOT / "results/final-test-rebuild/rebuild_reference.csv", "tables/rebuild_reference.csv"),
        (ROOT / "results/final-writegate2-predictive/risk_predictive_summary.csv", "tables/risk_predictive_summary.csv"),
        (ROOT / "results/final-writegate2-predictive/risk_predictive_correlations.csv", "tables/risk_predictive_correlations.csv"),
        (ROOT / "results/report-main-core/RESULTS.md", "reports/validation_results.md"),
        (ROOT / "results/report-glove/RESULTS.md", "reports/glove_results.md"),
        (ROOT / "docs/PROJECT_AUDIT.md", "docs/PROJECT_AUDIT.md"),
        (ROOT / "docs/LITERATURE_MATRIX.md", "docs/LITERATURE_MATRIX.md"),
        (ROOT / "docs/RESEARCH_PROTOCOL.md", "docs/RESEARCH_PROTOCOL.md"),
        (ROOT / "docs/GO_NO_GO.md", "docs/GO_NO_GO.md"),
        (ROOT / "docs/CORRECTIONS.md", "docs/CORRECTIONS.md"),
        (ROOT / "docs/BUDGET_SWEEP.md", "docs/BUDGET_SWEEP.md"),
        (ROOT / "docs/BENCHMARK_EXTENSION.md", "docs/BENCHMARK_EXTENSION.md"),
        (ROOT / "docs/SHIFT_ROUTER_V8.md", "docs/SHIFT_ROUTER_V8.md"),
        (ROOT / "docs/GROUPED_SCAN.md", "docs/GROUPED_SCAN.md"),
        (ROOT / "docs/BATCH_STREAM.md", "docs/BATCH_STREAM.md"),
        (ROOT / "docs/GROUPED_STREAM_TARGET.md", "docs/GROUPED_STREAM_TARGET.md"),
        (ROOT / "docs/WHY_QUAKE_WINS.md", "docs/WHY_QUAKE_WINS.md"),
        (ROOT / "docs/PARTITION_GRANULARITY.md", "docs/PARTITION_GRANULARITY.md"),
        (ROOT / "docs/BATCH_ROBUST.md", "docs/BATCH_ROBUST.md"),
        (ROOT / "docs/OFFICIAL_QUAKE_APS.md", "docs/OFFICIAL_QUAKE_APS.md"),
        (ROOT / "docs/OFFICIAL_QUAKE_MAINTENANCE.md", "docs/OFFICIAL_QUAKE_MAINTENANCE.md"),
        (ROOT / "docs/OFFICIAL_QUAKE_SYNTHESIS.md", "docs/OFFICIAL_QUAKE_SYNTHESIS.md"),
        (ROOT / "docs/SCALE_10M.md", "docs/SCALE_10M.md"),
        (ROOT / "docs/SCALE_10M_DYNAMIC.md", "docs/SCALE_10M_DYNAMIC.md"),
        (ROOT / "reports/SHIFT-ANN_Benchmark_Extension_Report.pdf", "reports/benchmark_extension_report.pdf"),
        (ROOT / "reports/SHIFT-ANN_Benchmark_Extension_Talk.pdf", "reports/benchmark_extension_talk.pdf"),
        (ROOT / "reports/SHIFT-ANN_Router_Update_Report.pdf", "reports/router_update_report.pdf"),
        (ROOT / "reports/SHIFT-ANN_Router_Update_Talk.pdf", "reports/router_update_talk.pdf"),
        (ROOT / "reports/SHIFT-ANN_Final_Report.pdf", "reports/final_report.pdf"),
        (ROOT / "reports/SHIFT-ANN_Final_Report.docx", "reports/final_report.docx"),
        (ROOT / "reports/SHIFT-ANN_Final_Talk.pdf", "reports/final_talk.pdf"),
        (ROOT / "reports/SHIFT-ANN_Final_Talk.pptx", "reports/final_talk.pptx"),
        (ROOT / "reports/data/bench-v3/combined_windows.csv", "bench_v3/combined_windows.csv"),
        (ROOT / "reports/data/bench-v3/README.md", "bench_v3/README.md"),
        (ROOT / "reports/data/bench-v3/aggregate_summary.csv", "bench_v3/aggregate_summary.csv"),
        (ROOT / "reports/data/bench-v3/seed_summary.csv", "bench_v3/seed_summary.csv"),
        (ROOT / "reports/data/bench-v3/paired_summary.csv", "bench_v3/paired_summary.csv"),
        (ROOT / "reports/data/bench-v3/prediction_analysis.csv", "bench_v3/prediction_analysis.csv"),
        (ROOT / "reports/data/bench-v3/maintenance_effect_summary.csv", "bench_v3/maintenance_effect_summary.csv"),
        (ROOT / "reports/data/bench-v3/manifest.json", "bench_v3/manifest.json"),
        (ROOT / "shiftann/benchmarks/ivf.py", "code/benchmarks/ivf.py"),
        (ROOT / "shiftann/benchmarks/methods.py", "code/benchmarks/methods.py"),
        (ROOT / "shiftann/benchmarks/workloads.py", "code/benchmarks/workloads.py"),
        (ROOT / "shiftann/benchmarks/run.py", "code/benchmarks/run.py"),
        (ROOT / "shiftann/benchmarks/combine.py", "code/benchmarks/combine.py"),
        (ROOT / "shiftann/benchmarks/combine_router.py", "code/benchmarks/combine_router.py"),
        (ROOT / "shiftann/benchmarks/combine_heldout.py", "code/benchmarks/combine_heldout.py"),
        (ROOT / "reports/build_benchmark_extension.py", "code/build_benchmark_extension.py"),
        (ROOT / "reports/build_router_update.py", "code/build_router_update.py"),
        (ROOT / "shiftann/benchmarks/grouped_scan_bench.py", "code/benchmarks/grouped_scan_bench.py"),
        (ROOT / "shiftann/benchmarks/grouped_scan_frontier.py", "code/benchmarks/grouped_scan_frontier.py"),
        (ROOT / "shiftann/benchmarks/batch_stream_bench.py", "code/benchmarks/batch_stream_bench.py"),
        (ROOT / "shiftann/benchmarks/grouped_stream_sweep.py", "code/benchmarks/grouped_stream_sweep.py"),
        (ROOT / "shiftann/benchmarks/partition_granularity_bench.py", "code/benchmarks/partition_granularity_bench.py"),
        (ROOT / "shiftann/benchmarks/select_granularity.py", "code/benchmarks/select_granularity.py"),
        (ROOT / "shiftann/benchmarks/official_quake_aps.py", "code/benchmarks/official_quake_aps.py"),
        (ROOT / "shiftann/benchmarks/quake_scale_static.py", "code/benchmarks/quake_scale_static.py"),
        (ROOT / "shiftann/benchmarks/quake_scale_dynamic.py", "code/benchmarks/quake_scale_dynamic.py"),
        (ROOT / "shiftann/backend.py", "code/backend.py"),
        (ROOT / "reports/data/bench-v27/README.md", "bench_v27/README.md"),
        (ROOT / "reports/data/bench-v27-full/partition_granularity_summary.csv", "bench_v27/full_summary.csv"),
        (ROOT / "reports/data/bench-v27-optimized/partition_granularity_summary.csv", "bench_v27/optimized_summary.csv"),
        (ROOT / "reports/data/bench-v27-optimized/selection_099.csv", "bench_v27/selection_099.csv"),
        (ROOT / "reports/data/bench-v27-optimized/selection_0995.csv", "bench_v27/selection_0995.csv"),
        (ROOT / "reports/data/bench-v27-multiseed/partition_granularity_summary.csv", "bench_v27/multiseed_summary.csv"),
        (ROOT / "reports/data/bench-v27-multiseed/README.md", "bench_v27/multiseed_README.md"),
        (ROOT / "reports/data/bench-v27-multiseed/selection_099.csv", "bench_v27/multiseed_selection_099.csv"),
        (ROOT / "reports/data/bench-v27-multiseed/partition_granularity_total_summary.csv", "bench_v27/multiseed_total_summary.csv"),
        (ROOT / "reports/data/bench-v27-multiseed/selection_total_099.csv", "bench_v27/multiseed_selection_total_099.csv"),
        (ROOT / "reports/data/bench-v28/batch_stream_summary.csv", "bench_v28/batch_stream_summary.csv"),
        (ROOT / "reports/data/bench-v28-glove/batch_stream_summary.csv", "bench_v28/glove_batch_stream_summary.csv"),
        (ROOT / "reports/data/bench-v30-sift/batch_stream_summary.csv", "bench_v30/sift_batch_stream_summary.csv"),
        (ROOT / "reports/data/bench-v30-candor/batch_stream_summary.csv", "bench_v30/candor_batch_stream_summary.csv"),
        (ROOT / "reports/data/bench-v31/official_quake_summary.csv", "bench_v31/official_quake_summary.csv"),
        (ROOT / "reports/data/bench-v31/official_quake_windows.csv", "bench_v31/official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v31-s5/official_quake_summary.csv", "bench_v31/s5_official_quake_summary.csv"),
        (ROOT / "reports/data/bench-v31-s5/official_quake_windows.csv", "bench_v31/s5_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v31-glove/official_quake_summary.csv", "bench_v31/glove_official_quake_summary.csv"),
        (ROOT / "reports/data/bench-v31-glove/official_quake_windows.csv", "bench_v31/glove_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v31-glove-s5/official_quake_summary.csv", "bench_v31/glove_s5_official_quake_summary.csv"),
        (ROOT / "reports/data/bench-v31-glove-s5/official_quake_windows.csv", "bench_v31/glove_s5_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v32-s3/official_quake_windows.csv", "bench_v32/s3_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v32-s5/official_quake_windows.csv", "bench_v32/s5_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v32-seed45-s3-frozen/official_quake_windows.csv", "bench_v32/seed45_s3_frozen_windows.csv"),
        (ROOT / "reports/data/bench-v32-seed45-s3-maint/official_quake_windows.csv", "bench_v32/seed45_s3_maint_windows.csv"),
        (ROOT / "reports/data/bench-v32-seed45-s5-frozen/official_quake_windows.csv", "bench_v32/seed45_s5_frozen_windows.csv"),
        (ROOT / "reports/data/bench-v32-seed45-s5-maint/official_quake_windows.csv", "bench_v32/seed45_s5_maint_windows.csv"),
        (ROOT / "reports/data/bench-v31-candor/official_quake_summary.csv", "bench_v31/candor_official_quake_summary.csv"),
        (ROOT / "reports/data/bench-v31-candor/official_quake_windows.csv", "bench_v31/candor_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v32-candor/official_quake_summary.csv", "bench_v32/candor_official_quake_summary.csv"),
        (ROOT / "reports/data/bench-v32-candor/official_quake_windows.csv", "bench_v32/candor_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v32-glove-s3/official_quake_windows.csv", "bench_v32/glove_s3_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v32-glove-s5/official_quake_windows.csv", "bench_v32/glove_s5_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v31-candor-seed45/official_quake_windows.csv", "bench_v31/candor_seed45_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v32-candor-seed45/official_quake_windows.csv", "bench_v32/candor_seed45_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v32-seed46-s3-frozen/official_quake_windows.csv", "bench_v32/seed46_s3_frozen_windows.csv"),
        (ROOT / "reports/data/bench-v32-seed46-s3-maint/official_quake_windows.csv", "bench_v32/seed46_s3_maint_windows.csv"),
        (ROOT / "reports/data/bench-v32-seed46-s5-frozen/official_quake_windows.csv", "bench_v32/seed46_s5_frozen_windows.csv"),
        (ROOT / "reports/data/bench-v32-seed46-s5-maint/official_quake_windows.csv", "bench_v32/seed46_s5_maint_windows.csv"),
        (ROOT / "reports/data/bench-v31-candor-seed46/official_quake_windows.csv", "bench_v31/candor_seed46_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v32-candor-seed46/official_quake_windows.csv", "bench_v32/candor_seed46_official_quake_windows.csv"),
        (ROOT / "reports/data/bench-v33-sift10m/scale_static.csv", "bench_v33/nlist512_scale_static.csv"),
        (ROOT / "reports/data/bench-v33-sift10m-nlist1024/scale_static.csv", "bench_v33/nlist1024_scale_static.csv"),
        (ROOT / "reports/data/bench-v33-sift10m-nlist2048/scale_static.csv", "bench_v33/nlist2048_scale_static.csv"),
        (ROOT / "reports/data/bench-v34-sift10m-dynamic/scale_dynamic_summary.csv", "bench_v34/nosplit_scale_dynamic_summary.csv"),
        (ROOT / "reports/data/bench-v34-sift10m-dynamic-maint/scale_dynamic_summary.csv", "bench_v34/maint_scale_dynamic_summary.csv"),
        (ROOT / "reports/append_extension_to_final.py", "code/append_extension_to_final.py"),
        (ROOT / "reports/append_extension_to_talk.py", "code/append_extension_to_talk.py"),
        (ROOT / "reports/append_batch_to_final.py", "code/append_batch_to_final.py"),
        (ROOT / "reports/append_batch_to_talk.py", "code/append_batch_to_talk.py"),
        (ROOT / "reports/append_batch_robustness_to_final.py", "code/append_batch_robustness_to_final.py"),
        (ROOT / "reports/append_batch_robustness_to_talk.py", "code/append_batch_robustness_to_talk.py"),
        (ROOT / "reports/append_granularity_to_final.py", "code/append_granularity_to_final.py"),
        (ROOT / "reports/append_granularity_to_talk.py", "code/append_granularity_to_talk.py"),
        (ROOT / "reports/fix_granularity_appendix.py", "code/fix_granularity_appendix.py"),
        (ROOT / "reports/fix_granularity_talk.py", "code/fix_granularity_talk.py"),
        (ROOT / "reports/append_v28_to_final.py", "code/append_v28_to_final.py"),
        (ROOT / "reports/append_v28_to_talk.py", "code/append_v28_to_talk.py"),
        (ROOT / "reports/append_official_aps_to_final.py", "code/append_official_aps_to_final.py"),
        (ROOT / "reports/append_official_aps_to_talk.py", "code/append_official_aps_to_talk.py"),
        (ROOT / "reports/append_official_maint_to_final.py", "code/append_official_maint_to_final.py"),
        (ROOT / "reports/append_official_maint_to_talk.py", "code/append_official_maint_to_talk.py"),
        (ROOT / "reports/append_synthesis_to_final.py", "code/append_synthesis_to_final.py"),
        (ROOT / "reports/append_synthesis_to_talk.py", "code/append_synthesis_to_talk.py"),
        (ROOT / "reports/append_scale10m_to_final.py", "code/append_scale10m_to_final.py"),
        (ROOT / "reports/append_scale10m_to_talk.py", "code/append_scale10m_to_talk.py"),
        (ROOT / "reports/append_scale10m_dynamic_to_final.py", "code/append_scale10m_dynamic_to_final.py"),
        (ROOT / "reports/append_scale10m_dynamic_to_talk.py", "code/append_scale10m_dynamic_to_talk.py"),
        (ROOT / "tests/test_benchmark_ivf.py", "code/tests/test_benchmark_ivf.py"),
        (ROOT / "configs/benchmarks/final_sift.yaml", "configs/final_sift.yaml"),
        (ROOT / "configs/benchmarks/final_sift_s5.yaml", "configs/final_sift_s5.yaml"),
        (ROOT / "configs/benchmarks/final_sift_baselines.yaml", "configs/final_sift_baselines.yaml"),
        (ROOT / "configs/benchmarks/final_glove.yaml", "configs/final_glove.yaml"),
        (ROOT / "configs/benchmarks/final_glove_s5.yaml", "configs/final_glove_s5.yaml"),
        (ROOT / "configs/benchmarks/final_glove_baselines.yaml", "configs/final_glove_baselines.yaml"),
        (ROOT / "configs/benchmarks/final_candor_stable.yaml", "configs/final_candor_stable.yaml"),
        (ROOT / "configs/benchmarks/candor_baselines_stable.yaml", "configs/candor_baselines_stable.yaml"),
        (ROOT / "configs/benchmarks/final_sift_router.yaml", "configs/final_sift_router.yaml"),
        (ROOT / "configs/benchmarks/final_glove_router.yaml", "configs/final_glove_router.yaml"),
        (ROOT / "configs/benchmarks/final_candor_calibrated.yaml", "configs/final_candor_calibrated.yaml"),
        (ROOT / "configs/benchmarks/pilot_quakerefine.yaml", "configs/pilot_quakerefine.yaml"),
        (ROOT / "configs/benchmarks/pilot_aps.yaml", "configs/pilot_aps.yaml"),
        (ROOT / "configs/benchmarks/pilot_geometric_aps.yaml", "configs/pilot_geometric_aps.yaml"),
        (ROOT / "configs/benchmarks/pilot_geometric_aps_targets.yaml", "configs/pilot_geometric_aps_targets.yaml"),
        (ROOT / "configs/benchmarks/pilot_geometric_aps_995.yaml", "configs/pilot_geometric_aps_995.yaml"),
        (ROOT / "configs/benchmarks/candor_router_cap.yaml", "configs/candor_router_cap.yaml"),
        (ROOT / "configs/benchmarks/heldout_router_seed48.yaml", "configs/heldout_router_seed48.yaml"),
        (ROOT / "configs/benchmarks/heldout_recall_control.yaml", "configs/heldout_recall_control.yaml"),
        (ROOT / "configs/benchmarks/heldout_recall_online.yaml", "configs/heldout_recall_online.yaml"),
        (ROOT / "configs/benchmarks/heldout_recall_online88.yaml", "configs/heldout_recall_online88.yaml"),
        (ROOT / "configs/benchmarks/heldout_recall_periodic.yaml", "configs/heldout_recall_periodic.yaml"),
        (ROOT / "patches/quake-delete-map.patch", "patches/quake-delete-map.patch"),
    ]
    for path, label in candidates:
        entry = add(path, label)
        if entry:
            manifest.append(entry)
    for path in sorted((ROOT / "results/report-writegate2/figures").glob("*.png")):
        manifest.append(add(path, f"figures/{path.name}"))
    for path in sorted((ROOT / "reports/data/bench-v3/figures").glob("*.png")):
        manifest.append(add(path, f"figures/bench_v3/{path.name}"))
    for name in (
        "combined_windows.csv",
        "aggregate_summary.csv",
        "seed_summary.csv",
        "paired_summary.csv",
        "prediction_analysis.csv",
        "maintenance_effect_summary.csv",
        "README.md",
        "manifest.json",
    ):
        manifest.append(add(ROOT / "reports/data/bench-v8" / name, f"bench_v8/{name}"))
    for path in sorted((ROOT / "reports/data/bench-v8/figures").glob("*.png")):
        manifest.append(add(path, f"figures/bench_v8/{path.name}"))
    manifest.append(
        add(
            ROOT / "results/bench-v11/candor/window_records.csv",
            "bench_v11/candor_window_records.csv",
        )
    )
    manifest.append(
        add(
            ROOT / "results/bench-v10/pilot2/window_records.csv",
            "bench_v10/geometric_aps_target_sweep.csv",
        )
    )
    manifest.append(
        add(
            ROOT / "results/bench-v10/pilot3/window_records.csv",
            "bench_v10/geometric_aps_995_100.csv",
        )
    )
    for name in (
        "combined_windows.csv",
        "aggregate_summary.csv",
        "seed_summary.csv",
        "paired_summary.csv",
        "prediction_analysis.csv",
        "maintenance_effect_summary.csv",
        "manifest.json",
    ):
        manifest.append(add(ROOT / "reports/data/bench-v12" / name, f"bench_v12/{name}"))
    for path in sorted((ROOT / "reports/data/bench-v12/figures").glob("*.png")):
        manifest.append(add(path, f"figures/bench_v12/{path.name}"))
    for name in (
        "combined_windows.csv",
        "aggregate_summary.csv",
        "seed_summary.csv",
        "paired_summary.csv",
        "prediction_analysis.csv",
        "maintenance_effect_summary.csv",
        "README.md",
        "manifest.json",
    ):
        manifest.append(add(ROOT / "reports/data/bench-v15" / name, f"bench_v15/{name}"))
    for path in sorted((ROOT / "reports/data/bench-v15/figures").glob("*.png")):
        manifest.append(add(path, f"figures/bench_v15/{path.name}"))
    for name in (
        "combined_windows.csv",
        "aggregate_summary.csv",
        "seed_summary.csv",
        "paired_summary.csv",
        "prediction_analysis.csv",
        "maintenance_effect_summary.csv",
        "README.md",
        "manifest.json",
    ):
        manifest.append(add(ROOT / "reports/data/bench-v16" / name, f"bench_v16/{name}"))
    for path in sorted((ROOT / "reports/data/bench-v16/figures").glob("*.png")):
        manifest.append(add(path, f"figures/bench_v16/{path.name}"))
    for name in ("grouped_scan.csv", "grouped_scan.json", "README.md"):
        manifest.append(add(ROOT / "reports/data/bench-v17" / name, f"bench_v17/{name}"))
    for name in (
        "grouped_frontier_sift.csv",
        "grouped_frontier_glove.csv",
        "README.md",
    ):
        manifest.append(add(ROOT / "reports/data/bench-v18" / name, f"bench_v18/{name}"))
    for name in (
        "batch_stream_windows.csv",
        "batch_stream_summary.csv",
        "README.md",
        "manifest.json",
    ):
        manifest.append(add(ROOT / "reports/data/bench-v19" / name, f"bench_v19/{name}"))
    for version in ("bench-v20", "bench-v21", "bench-v22", "bench-v23"):
        for name in (
            "batch_stream_windows.csv",
            "batch_stream_summary.csv",
            "README.md",
            "manifest.json",
        ):
            manifest.append(
                add(ROOT / "reports/data" / version / name, f"{version}/{name}")
            )
    for subdir in ("sift", "glove", "glove_high", "candor"):
        for name in (
            "grouped_stream_sweep_windows.csv",
            "grouped_stream_sweep_summary.csv",
            "grouped_stream_sweep_selected.csv",
        ):
            manifest.append(
                add(
                    ROOT / "reports/data/bench-v24" / subdir / name,
                    f"bench_v24/{subdir}/{name}",
                )
            )
    manifest.append(add(ROOT / "reports/data/bench-v24/README.md", "bench_v24/README.md"))
    for subdir in ("sift", "glove"):
        for name in (
            "grouped_stream_sweep_windows.csv",
            "grouped_stream_sweep_summary.csv",
            "grouped_stream_sweep_selected.csv",
        ):
            manifest.append(
                add(
                    ROOT / "reports/data/bench-v25" / subdir / name,
                    f"bench_v25/{subdir}/{name}",
                )
            )
    manifest.append(add(ROOT / "reports/data/bench-v25/README.md", "bench_v25/README.md"))
    for name in ("batch_stream_windows.csv", "batch_stream_summary.csv", "manifest.json"):
        manifest.append(add(ROOT / "reports/data/bench-v26/main" / name, f"bench_v26/{name}"))
    manifest.append(add(ROOT / "reports/data/bench-v26/README.md", "bench_v26/README.md"))
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2))
    archive = shutil.make_archive(
        str(ROOT / "reports" / "SHIFT-ANN_Evidence"), "zip", root_dir=OUT
    )
    print(archive)


if __name__ == "__main__":
    main()

