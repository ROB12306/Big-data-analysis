# Corrections to the Midterm Artifacts

The midterm survey, deck and notebook are preserved as historical artifacts.
The full-scale study changes four claims:

1. **The 50k PILOT_NO_GO is not a test of adaptive maintenance.** The old
   workload had almost no headroom: Frozen recall stayed near the SLO target.
   The full SIFT1M workload creates a 40–50% tail-latency degradation while
   recall remains 0.91–0.93.
2. **The fixed monitoring lattice is not a demonstrated advantage.** It adds
   1–3% online CPU and does not beat a zero-monitor write gate. The lattice is
   useful as a diagnostic, not as the contribution.
3. **A tuned clock is not a strawman.** A period-2 Clock with six calls per
   12-window stream recovers the S3/S5 tail and is the strongest simple
   baseline. The correct comparison is a cost-quality frontier, not an assumed
   superiority over Clock.
4. **Query drift alone does not justify maintenance.** S2 skips all maintenance
   with no recall or p95 loss. The write activity, not query movement alone,
   determines whether maintenance has work to do.

The old Notebook reports and PDFs remain at their original paths. Do not edit
their measured tables in place; cite this file and the final report for the
reinterpretation.

## 2026-11-30: Streaming S5 event-order correction

The original runner applied deletes before inserts inside a window. The S5
generator constructs each window by inserting first and then choosing deletes
from the updated live set, so a delete can target an ID inserted in the same
window. Quake's remove operation ignores unknown IDs, which means the earlier
S5 runs could silently under-delete instead of failing.

The benchmark runner and `shiftann/runner.py` now apply inserts before deletes.
The new S5 evidence is:

- `results/bench-v3/sift-s5-v2/`
- `results/bench-v3/glove-s5-v2/`
- `reports/data/bench-v3/`

**The old S5 absolute numbers in
`results/final-writegate2` and `results/report-writegate2` must not be cited.**
The old S3 and S2 conclusions are unaffected by this ordering bug; the S5
maintenance-effect magnitude and live-set size are superseded by the corrected
runs.

## 2026-11-30: CANDOR protocol, not the official harness

The CANDOR row uses the official SIFT runbook shape (50K initial, then 950K
sequential inserts) and exact dynamic ground truth in the common Python
backend. It does not use the official PyCANDY/C++ CANDOR harness. Results must
be labelled `CANDOR-compatible protocol`, never `official CANDOR-Bench result`.

## 2026-11-30: Paper-reproduced baselines

DeDrift and Ada-IVF have no official code that could be found; SPFresh's
official build requires the SPDK/SPTAG stack and was not executed. Those rows
are paper-reproduced on the common IVF-Flat backend. The Quake row in the new
extension is a reproduced cost-model scheduler; the earlier SHIFT runs use the
compiled official Quake library. Do not label either row as an official
three-system comparison.

## 2026-11-30: Calibration selection rule

The protocol says to select the smallest nprobe that reaches the target recall.
The implementation previously selected the lowest measured p95 among eligible
nprobe values. Timing noise could therefore select a larger nprobe on rerun:
CANDOR selected 24 in one run and 16 in another. The selector is now
`min(eligible, key=nprobe)`. CANDOR was rerun from scratch with nprobe 16 in
`results/bench-v9/candor/`. SIFT/GloVe selected the same nprobe values before
and after the fix, so their earlier runs remain comparable.

