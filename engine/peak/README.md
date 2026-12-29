# Eliminate the wrap guard when building a ring

**Use one independent period if the worker already paints on the GPU.** A [ring](../ring/README.md) handles the join itself. A repeated guard and thousands of extra texture views are useful to a different reader. Removing them cut peak process memory in all eight M5 Max comparisons. Limiting the worker to one command by itself had almost no effect on peak memory.

| Setup | CPU to ready ms | Wall to ready ms | Paint GPU ms | Ready MiB | Peak MiB |
|---|---:|---:|---:|---:|---:|
| A, full views, queue 8 | 35.00 | 61.22 | 0.139 | 50.59 | 164.52 |
| B, full views, queue 1 | 34.64 | 58.70 | 0.139 | 50.57 | 164.55 |
| C, one period, queue 8 | 31.93 | 57.03 | 0.110 | 40.12 | 154.04 |
| D, one period, queue 1 | 31.41 | 56.70 | 0.110 | 40.20 | 154.08 |

Each number is a median of eight fresh processes. Comparing A with D **within** a block gave median reductions of 11.9% CPU, 7.3% wall time, 20.7% GPU execution, 20.7% ready footprint and 6.35% peak footprint. The time starts before Metal setup, after parsing the workload. The footprint peak is the process lifetime high water mark at the ready checkpoint. Ready memory here is an immediate reading. The lower end memory in the paced [ring study](../ring/README.md) was measured much later.

## Why the peak stays high

With D the median physical footprint was 7.59 MiB after encoding and 154.04 MiB after the paint finished. The graphics ledger at that point read 147.47 MiB. Metal's current allocated size read 19.20 MiB. Those counters overlap and cover different costs. Adding up explicitly allocated texture bytes would have missed most of this peak. The gap is an observation around the first GPU command. It does not identify the driver's internal allocation.

[DMOnePaint.h](DMOnePaint.h) allocates a single shared linear texture on a worker. The caller supplies the encoder and the byte limit for the temporary result. The worker checks command completion before any CPU read. Give the completed texture to [DMRingPage](../ring/DMRingPage.h), then release the temporary. Budget both allocations during the transition and retain the last good generation until the replacement succeeds. This blocking helper must stay off the input and presentation threads.

Each configuration matched the reference Metal readback for all 1,215 positions, including fractional moves and the seam. Those four validation processes were separate from the 32 measurements. No timing or power estimate for presentation follows from these startup observations.

## Reproduce

Run `python3 -B engine/peak/report.py` from the repository root to validate the checked-in data. To collect new data on the same chip, first prepare a [ring kit](../ring/README.md) and run its image audit. Use `python3 -B engine/peak/report.py --collect /path/to/kit build/fresh-peak` with a new output directory. The verifier checks both kit manifests, source digests, the input tape, validation images, stage order, raw data and the derived tables.

[Plan](PLAN.md) · [32 processes](m5/observations.csv) · [Stage medians](m5/summary.csv) · [Matched results](m5/paired.csv) · [Provenance](m5/environment.json)
