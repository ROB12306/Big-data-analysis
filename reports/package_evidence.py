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
        (ROOT / "patches/quake-delete-map.patch", "patches/quake-delete-map.patch"),
    ]
    for path, label in candidates:
        entry = add(path, label)
        if entry:
            manifest.append(entry)
    for path in sorted((ROOT / "results/report-writegate2/figures").glob("*.png")):
        manifest.append(add(path, f"figures/{path.name}"))
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2))
    archive = shutil.make_archive(
        str(ROOT / "reports" / "SHIFT-ANN_Evidence"), "zip", root_dir=OUT
    )
    print(archive)


if __name__ == "__main__":
    main()

