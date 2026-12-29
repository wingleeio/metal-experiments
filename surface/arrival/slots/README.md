# Release the preparation queue after the paint completes

**This removed roughly 80 MiB of peak process memory on M4 Pro and 128 MiB on M5 Max.** The [compressed page](../direct/README.md) is a 462 × 1,729 texture painted once with compute, then sampled in a render pass. A classic Metal render queue kept the lower peak when the completed preparation queue went away. Keeping the preparation queue alive alongside a Metal 4 render queue brought the spike back. This is a one-time transition during setup. Creating a new command queue every frame would defeat reuse.

## Which change mattered?

The initial X and Z comparison changed two things. Z reused command buffers **and** released the old queue. The [follow-up](lifetime.py) varied these separately in five fresh processes per configuration per machine, rotating each configuration through every position. Each process ran 2,048 draws, drained them, paused for 200 ms and read one row of the last image. That row’s SHA-256 was the same across all five configurations on each chip. This diagnostic checks footprint. The complete image tests below cover X and Z.

* **same** uses one classic queue to paint and draw.
* **draw** and **reuse** use a separate render queue, classic and Metal 4 respectively. The one-time preparation queue goes out of scope after the paint has completed. All three of the output texture, coordinate table and source texture stay available for drawing.
* **draw-keep** and **reuse-keep** change only one strong reference. They keep the preparation queue alive until after the final sample.

All numbers are process MiB. Ready, first and 2,048 are medians. Peak is the lifetime high-water mark taken after the quiet interval, before readback. It includes setup.

| Configuration | Ready | First draw | 2,048 | Peak min | Peak median | Peak max |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · same | 91.3 | 213.9 | 216.5 | 216.4 | 216.5 | 216.5 |
| M4 Pro · draw | 90.5 | 133.9 | 136.5 | 136.5 | 136.5 | 147.4 |
| M4 Pro · draw-keep | 90.5 | 213.9 | 216.5 | 216.5 | 216.5 | 218.0 |
| M4 Pro · reuse | 86.5 | 133.8 | 136.2 | 136.2 | 136.2 | 136.3 |
| M4 Pro · reuse-keep | 90.6 | 214.1 | 216.6 | 216.5 | 216.6 | 216.6 |
| M5 Max · same | 138.9 | 328.8 | 332.7 | 331.1 | 332.7 | 333.8 |
| M5 Max · draw | 139.0 | 200.8 | 204.7 | 203.4 | 204.7 | 205.6 |
| M5 Max · draw-keep | 138.9 | 328.8 | 333.4 | 331.6 | 333.4 | 333.9 |
| M5 Max · reuse | 135.1 | 200.6 | 203.0 | 203.0 | 203.0 | 203.5 |
| M5 Max · reuse-keep | 139.1 | 329.0 | 331.4 | 331.3 | 331.4 | 331.8 |

With a separate classic render queue, retaining the previous queue added 69.1–80.2 MiB on M4 Pro and 126.9–130.4 MiB on M5 Max in the five matched blocks. The Metal 4 ranges were 80.3–80.4 MiB and 128.2–128.5 MiB. These results establish the effect of the queue lifetime in this workload. They give no direct visibility into the driver's allocation strategy. If the app already has a busy compute queue elsewhere, test the transition there before assuming the same saving.

[Five cases on M4 Pro](queues-m4) · [M5 Max](queues-m5)

## Hold the output constant

All four paths process 1,129 input packets and keep the same guarded movement and the same admission policy. There are 1,215 requested outputs per run. Each successful request draws one triangle into one shared BGRA8 destination, with a discard load and store action. A queue is bounded to two unfinished submissions. The test owns the final texture. No display, application or window is created.

| Label | Source | Final encoder |
|---|---|---|
| D | Dictionary and R8 atlas | Classic Metal |
| M | Same dictionary | Reusable Metal 4 |
| X | Smaller page and coordinate tables | Classic Metal |
| Z | Same smaller page | Reusable Metal 4 |

The [Dream entry point](triangle.dream) issues the draw with the same texture and buffer slots on both shader stages. [Reuse.h](Reuse.h) creates a command queue, residency set, two allocators, two command buffers, argument tables and two 256-byte-aligned view parameters. Each draw writes a 16-byte viewport into a free slot. The feedback handler records the GPU interval and publishes completion. Only then may the owner [reset the allocator](https://developer.apple.com/documentation/metal/mtl4commandallocator/reset%28%29) and reuse the slot. End-of-run drain, setup waits and diagnostic probes stay outside the hot path.

The [image audit](report.py) requires all 3,072 integer origins to match and the 1,215 rendered image records per source to match the previous [direct draw](../direct/README.md) on the same machine. This includes 512 fractional origins. Metal validation is on in the separate pixel check. It is off in the timed runs.

## The first command has two different costs

An empty command on D produced under 0.25 MiB of additional footprint on either device. A real render command on the same scene cost 124 MiB and 190 MiB. On both chips, most of the change appeared in the graphics ledger, even on a scene with a source smaller than 1 MiB. Explicit Metal resource allocations rose by less than 1 MiB. Summing the texture and buffer sizes alone misses this effect.

Median differences in MiB for an empty submission immediately after setup, from the three diagnostics that include it. A negative value is a net reduction during the interval.

| Control | Footprint Δ | Graphics ledger Δ | Device allocated Δ |
|---|---:|---:|---:|
| M4 Pro · D | 0.22 | 0.03 | 0.00 |
| M4 Pro · X | -0.81 | -0.81 | 0.00 |
| M5 Max · D | 0.09 | 0.03 | 0.00 |
| M5 Max · X | -0.81 | -0.81 | 0.00 |

The following rows use the three independent processes per client **without** an empty command. Deltas are the median reading immediately after the first complete draw minus the median reading before it. Device allocated is `currentAllocatedSize`. Heap is the sum of [allocator heap sizes](https://developer.apple.com/documentation/metal/mtl4commandallocator/allocatedsize%28%29) for the two Metal 4 slots. The last column is the heap size after 2,048 draws. Zeroes for the classic API mean no Metal 4 allocator objects. The columns are separate views of memory and should not be added.

| Client | Footprint Δ | Graphics ledger Δ | Device allocated Δ | Heap Δ | Heap at 2,048 |
|---|---:|---:|---:|---:|---:|
## The first command has two different costs

An empty command on D produced under 0.25 MiB of additional footprint on either device. A real render command on the same scene cost 124 MiB and 190 MiB. On both chips, most of the change appeared in the graphics ledger, even on a scene with a source smaller than 1 MiB. Explicit Metal resource allocations rose by less than 1 MiB. Summing the texture and buffer sizes alone misses this effect.

Median differences in MiB for an empty submission immediately after setup, from the three diagnostics that include it. A negative value is a net reduction during the interval.

| Control | Footprint Δ | Graphics ledger Δ | Device allocated Δ |
|---|---:|---:|---:|
@empty

The following rows use the three independent processes per client **without** an empty command. Deltas are the median reading immediately after the first complete draw minus the median reading before it. Device allocated is `currentAllocatedSize`. Heap is the sum of [allocator heap sizes](https://developer.apple.com/documentation/metal/mtl4commandallocator/allocatedsize%28%29) for the two Metal 4 slots. The last column is the heap size after 2,048 draws. Zeroes for the classic API mean no Metal 4 allocator objects. The columns are separate views of memory and should not be added.

| Client | Footprint Δ | Graphics ledger Δ | Device allocated Δ | Heap Δ | Heap at 2,048 |
|---|---:|---:|---:|---:|---:|
@first

Median physical footprint through a burst of 2,048 draws, in MiB. Release is immediately after dropping the renderer's resources. Idle is sampled 800 ms later. The last command is already complete at the start of the quiet interval.

| Client | Ready | First | 16 | 2,048 | Quiet 200 ms | Release | Idle |
|---|---:|---:|---:|---:|---:|---:|---:|
@memory

One additional traced process per client uses the 1,215 positions paced at their original times. Waiting for 200 ms on a quiet renderer retained most of the footprint. Releasing it returned most of that memory by the final reading. A reactivated renderer would have to pay startup costs again.

| Client | Ready | First | End | Quiet 200 ms | Release | Idle |
|---|---:|---:|---:|---:|---:|---:|
@paced

[All diagnostic readings on M4 Pro](memory-m4) · [M5 Max](memory-m5)

Median physical footprint through a burst of 2,048 draws, in MiB. Release is immediately after dropping the renderer's resources. Idle is sampled 800 ms later. The last command is already complete at the start of the quiet interval.

| Client | Ready | First | 16 | 2,048 | Quiet 200 ms | Release | Idle |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · D | 7.0 | 131.2 | 133.5 | 133.7 | 133.7 | 98.1 | 7.6 |
| M4 Pro · X | 91.5 | 214.1 | 216.4 | 216.6 | 216.6 | 132.5 | 7.7 |
| M4 Pro · M | 7.1 | 131.0 | 133.4 | 133.4 | 133.4 | 106.9 | 7.4 |
| M4 Pro · Z | 89.3 | 133.9 | 136.3 | 136.3 | 136.3 | 108.7 | 7.5 |
| M5 Max · D | 7.7 | 197.8 | 200.2 | 202.0 | 202.0 | 201.6 | 9.2 |
| M5 Max · X | 140.1 | 329.2 | 331.5 | 333.1 | 333.1 | 295.5 | 9.7 |
| M5 Max · M | 7.8 | 197.8 | 200.2 | 200.3 | 200.3 | 179.1 | 15.4 |
| M5 Max · Z | 139.4 | 201.0 | 203.4 | 203.5 | 203.5 | 198.8 | 18.6 |

One additional traced process per client uses the 1,215 positions paced at their original times. Waiting for 200 ms on a quiet renderer retained most of the footprint. Releasing it returned most of that memory by the final reading. A reactivated renderer would have to pay startup costs again.

| Client | Ready | First | End | Quiet 200 ms | Release | Idle |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · D | 6.98 | 131.16 | 131.27 | 131.27 | 81.24 | 6.99 |
| M4 Pro · M | 7.16 | 131.08 | 133.55 | 133.55 | 113.00 | 7.47 |
| M4 Pro · X | 91.45 | 214.03 | 134.14 | 134.14 | 117.64 | 7.19 |
| M4 Pro · Z | 82.70 | 133.91 | 136.27 | 136.27 | 131.72 | 7.52 |
| M5 Max · D | 7.70 | 197.80 | 200.19 | 200.19 | 199.97 | 8.11 |
| M5 Max · M | 7.81 | 197.86 | 200.28 | 200.28 | 195.59 | 15.41 |
| M5 Max · X | 139.30 | 329.20 | 203.52 | 203.52 | 202.72 | 8.88 |
| M5 Max · Z | 131.53 | 201.27 | 203.64 | 203.64 | 182.94 | 18.75 |

[All diagnostic readings on M4 Pro](memory-m4) · [M5 Max](memory-m5)

## Reusable slots cut CPU time but did not solve GPU cost

On both GPUs and both sources, the median paired change in CPU time favored Metal 4. On both GPUs and both sources, median paired GPU time went **up**. Reusable slots did not pass the whole-GPU power test against either of the corresponding classic controls. The queue lifetime result above is useful even for a classic draw.

### Eight ordinary blocks per path

CPU time, GPU time, process energy, physical end footprint and peak are medians over an entire replay. Whole-GPU power is pooled, including every normal interval. Comparisons are within this test. Background work on both machines varied substantially between studies.

| Client | CPU ms | GPU ms | Process mJ | Pooled GPU mW | End MiB | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · D | 497.7 | 149.7 | 35.1 | 29.5 | 131.52 | 132.59 |
| M4 Pro · X | 501.8 | 119.4 | 37.7 | 95.2 | 134.30 | 214.10 |
| M4 Pro · M | 454.4 | 150.6 | 34.8 | 1055.5 | 133.80 | 133.80 |
| M4 Pro · Z | 449.2 | 119.9 | 35.1 | 3472.1 | 136.65 | 136.65 |
| M5 Max · D | 304.4 | 335.1 | 332.1 | 1609.0 | 198.27 | 198.36 |
| M5 Max · X | 302.8 | 317.5 | 337.9 | 1108.8 | 261.57 | 329.56 |
| M5 Max · M | 276.4 | 419.2 | 303.4 | 1341.4 | 200.80 | 200.82 |
| M5 Max · Z | 274.7 | 339.0 | 283.7 | 1120.5 | 203.91 | 203.91 |

Each method has 9,720 normal requests per Mac. The P99s are medians across blocks, in microseconds. Submit runs from app entry through submission. GPU measures execution. Due runs from the request date through completion. Contact measures scheduled contact to the end of input handling. A skip counts as a miss along with any request that finishes more than one 120 Hz period late. Worst is the longest request-to-completion time in any run. No submission waits on the GPU.

| Client | Submit P99 | GPU P99 | Due P99 | Contact P99 | Misses | Skips | Longest stale run | Worst ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · D | 231 | 129 | 1775 | 506 | 13 | 6 | 2 | 15.03 |
| M4 Pro · X | 235 | 106 | 1683 | 447 | 14 | 7 | 2 | 10.85 |
| M4 Pro · M | 227 | 130 | 1591 | 378 | 22 | 11 | 3 | 31.76 |
| M4 Pro · Z | 225 | 107 | 1571 | 238 | 9 | 6 | 2 | 10.94 |
| M5 Max · D | 133 | 1655 | 2019 | 103 | 1 | 0 | 1 | 9.13 |
| M5 Max · X | 135 | 1439 | 1839 | 233 | 4 | 0 | 1 | 13.64 |
| M5 Max · M | 136 | 2096 | 2368 | 288 | 0 | 0 | 0 | 6.63 |
| M5 Max · Z | 132 | 1454 | 1781 | 510 | 0 | 0 | 0 | 8.11 |

The two Metal 4 cases on M5 Max met every normal due date. The GPU P99s there were over the 500 µs goal for **every method** at the median. On M4 Pro all methods met both timing goals at the median. Only Z stayed below 0.1% misses.

### Work compared within each block

Each cell gives the median paired percentage change with the number of reductions in parentheses. Four counts blocks with lower CPU, GPU, end footprint and GPU power together. The last column further requires no additional misses.

| Candidate vs control | CPU time | GPU time | Process energy | End memory | GPU power | Four | Kept cadence too |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · M vs D | −8.42% (8) | +0.49% (2) | −12.35% (5) | +1.79% (0) | +1.28% (2) | 0 | 0 |
| M4 Pro · Z vs X | −12.98% (8) | +0.58% (2) | −0.38% (5) | +1.82% (0) | +1.64% (2) | 0 | 0 |
| M4 Pro · X vs D | +1.29% (2) | −20.34% (8) | −2.87% (5) | +2.12% (0) | −7.20% (7) | 0 | 0 |
| M4 Pro · Z vs M | −1.01% (5) | −20.34% (7) | −3.30% (5) | +2.12% (0) | −5.54% (6) | 0 | 0 |
| M5 Max · M vs D | −9.61% (7) | +32.75% (2) | −9.26% (7) | +1.28% (1) | +0.26% (4) | 0 | 0 |
| M5 Max · Z vs X | −4.43% (6) | +12.24% (2) | −15.89% (7) | −21.90% (7) | −2.88% (5) | 1 | 1 |
| M5 Max · X vs D | −2.15% (4) | −2.82% (5) | +1.31% (4) | +31.91% (0) | −1.58% (6) | 0 | 0 |
| M5 Max · Z vs M | +3.60% (3) | −16.25% (5) | −1.89% (5) | +1.56% (0) | −0.39% (4) | 0 | 0 |

These are the planned power checks in mW. A pass requires lower integrated energy in at least seven of eight normal blocks, lower medians in both orders and lower pooled power. None passed. On M4 Pro, X had seven lower readings against D and lower medians in both orders. The pooled difference was still +65.6 mW. There is no removal of spikes. The device meter includes other GPU clients. A large change cannot be attributed to this renderer from these observations. The thermal state was nominal in 48 of 48 processes on M4 Pro, and in 41 on M5 Max. The other seven were fair.

| Candidate vs control | Lower energy / 8 | Control first | Candidate first | Pooled change | Pass (1) |
|---|---:|---:|---:|---:|---:|
| M4 Pro · M vs D | 2 | -0.2 | +0.8 | +1026.0 | 0 |
| M4 Pro · Z vs X | 2 | +0.0 | +1.1 | +3377.0 | 0 |
| M4 Pro · X vs D | 7 | -2.2 | -1.9 | +65.6 | 0 |
| M4 Pro · Z vs M | 6 | +973.0 | -1.5 | +2416.6 | 0 |
| M5 Max · M vs D | 4 | +281.3 | -81.1 | -267.5 | 0 |
| M5 Max · Z vs X | 5 | +9.2 | -42.5 | +11.6 | 0 |
| M5 Max · X vs D | 6 | -111.1 | -6.4 | -500.1 | 0 |
| M5 Max · Z vs M | 4 | +18.7 | -188.8 | -221.0 | 0 |

### Four stress blocks per path

[Delay and admission](../admission/README.md) use 4,860 original requests per row. All methods suffered repeated stale frames when deprived of runnable time or slots. The long pauses were injected. This schedule does not estimate their prevalence. Late commands and skips are disjoint.

| Client | Skipped | Late commands | Misses | Longest stale run | Worst stale px | Gate max ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · D | 113 | 9 | 122 | 13 | 104 | 1.940 |
| M4 Pro · X | 109 | 6 | 115 | 13 | 104 | 1.370 |
| M4 Pro · M | 110 | 4 | 114 | 13 | 104 | 0.080 |
| M4 Pro · Z | 109 | 4 | 113 | 13 | 104 | 0.155 |
| M5 Max · D | 108 | 4 | 112 | 13 | 104 | 0.200 |
| M5 Max · X | 108 | 4 | 112 | 13 | 104 | 0.150 |
| M5 Max · M | 108 | 5 | 113 | 14 | 112 | 0.145 |
| M5 Max · Z | 108 | 4 | 112 | 13 | 104 | 0.026 |

[All M4 Pro results](m4) · [M5 Max](m5) · [Paired changes on M4 Pro](m4/differences.csv) · [M5 Max](m5/differences.csv)

## Reproduce

The [plan](PLAN.md) defines the queue comparison. Every timing block uses the same phase on all four renderers, with opposite order in the next block. Both studies price input and use a separate process for each run. The [memory probe](ledger.m) deliberately drains outstanding work at inspection boundaries. The first-draw sample follows exactly one completed render command. The paced probe warms 16 images and uses the 1,215 timestamped positions. Quiet and idle use 200 ms and 800 ms lower bounds after drain and release respectively. All memory results include process overhead.

From the repository root, these commands check the archived hashes and reproduce the tables. They do not submit GPU work.

```sh
python3 -B surface/arrival/slots/report.py
python3 -B surface/arrival/slots/lifetime.py
```

With the [Mac build environment](../../../README.md#build-on-a-mac) available, collect new data in a fresh kit. The shorter diagnostic can be run separately. These commands use real GPU textures and no test window.

```sh
./build.sh
./surface/tile/build.sh
./surface/arrival/direct/build.sh
./surface/arrival/slots/build.sh
python3 -B surface/arrival/slots/package.py build/queue-kit
(
  cd build/queue-kit
  ./Check.command memory ledger
  cp KIT.sha256 memory/
  /usr/bin/python3 -B compare.py measure time
  cp KIT.sha256 measure/
  /usr/bin/python3 -B ../../surface/arrival/slots/lifetime.py age --collect
)
python3 -B surface/arrival/slots/report.py build/queue-kit/measure --ledger build/queue-kit/memory --write
python3 -B surface/arrival/slots/report.py build/queue-kit/measure --ledger build/queue-kit/memory
python3 -B surface/arrival/slots/lifetime.py build/queue-kit/age
```

Keep the same binaries for both measurements. If a separate direct run was captured from the same Mac, pass its results directory as `--reference`. The supplied results require this match.
