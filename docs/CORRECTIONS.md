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

## 2026-11-30: GloVe target-0.99 is a mean target, not a worst-window target

`bench-v24` labelled GloVe nprobe 256 as a worst-window 0.99 solution. Its
minimum window is 0.982 on S3 and 0.983 on S5 after drift begins; the mean is
0.9911/0.9909. The correct labels are:

- mean-0.99: GloVe nprobe 256;
- worst-window-0.99: GloVe nprobe 384 (mean/min 0.9995/0.998 and 0.9993/0.998).

SIFT and CANDOR minima are already above 0.99 at nprobe 48, so their labels are
unchanged. The final deployment table in `bench-v27-optimized/selection_099.csv`
uses the worst-window criterion. The earlier statement that GloVe 256 is "the
0.99-target solution" must not be cited without the mean qualifier.

## 2026-11-30: Grouped-scan CPU values after merge vectorisation

`query_grouped` merged the running top-k one query at a time for every
list-query pair. Profiling showed this merge was about 80% of scan time on a
2048-list index. The merge now runs across all queries that share a list.
Recall is unchanged (a unit test checks grouped against per-query top-k).
Grouped search CPU drops by 16-29%, with larger reductions at wide nprobe.

The old grouped CPU values in `bench-v19`-`bench-v26` remain valid as historical
measurements of the old implementation, but they must not be mixed with new
vectorised-merge rows in one table. The vectorised rows are in
`bench-v27-optimized/`. Per-query (`query`) results are unaffected.

## 2026-11-30: Partition granularity selected on one seed is overfit

Seed 48 selected SIFT nlist 1024 / nprobe 64 and CANDOR 512 / 48 as the cheapest
strict worst-window 0.99 configurations. Multi-seed runs falsify both:

- SIFT 1024/64 falls to 0.989 on seeds 45-47;
- CANDOR 512/48 falls to 0.986 on seeds 45-46.

After charging update plus search, only SIFT S3 has a clear granularity win:
nlist 1024 / nprobe 80 is 109.63 s total versus 123.99 s for 512/64
(-11.6%). SIFT S5 stays at 512/48 (104.98 s; 1024/80 is 107.60 s, a tie).
CANDOR stays at 512/64 (88.59 s): 1024/80 saves 9.4% search CPU but raises
insert-assignment CPU from 41.96 to 52.25 s, so total CPU is 6.7% worse.
The earlier search-only selection picked 1024/80 for CANDOR; that is a
budget-accounting error, not a deployment result. Do not cite the seed-48
1024/64 or 512/48 numbers as deployment choices. GloVe remains single-seed
(512/384); its minimum margin is 0.998, so it is less likely to flip, but this
is not verified.

### Search-only granularity selection is not a budget comparison

The first multi-seed selection used `search_cpu_s` only. Changing `nlist` also
changes the insert-side assignment cost: every insert is compared against
`nlist` centroids. On CANDOR, nlist 1024 doubles the assignment cost enough to
turn a 9.4% search saving into a 6.7% total-CPU loss. The authoritative table
is `bench-v27-multiseed/partition_granularity_total_summary.csv` and
`selection_total_099.csv`, which sum update and search CPU. Any future
granularity claim must use the total ledger.

## 2026-11-30: Exact distance ties at SIFT/CANDOR boundaries

Per-query and grouped scans can return different IDs at identical distance.
On CANDOR, 30-38 of 2000 returned positions differ (1.5-1.9%), with zero
distance differences. The truth uses ID-ascending tie-breaking; the scan paths
use their own arbitrary order. Recall noise from this is about 0.05-0.1 pp.

Rows within 0.1 pp of a 0.99 threshold (for example SIFT 1024/64 at 0.989)
are borderline rather than hard failures. CANDOR 512/48 at 0.986 is a larger
gap and remains a real failure. Relative comparisons across configurations are
still valid because every row uses the same tie rule. A future exact
tie-aware recall metric would remove this ambiguity.

