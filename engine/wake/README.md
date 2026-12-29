# A CPU image while the Metal queue restarts

**This first implementation helped at wake and increased peak memory.** For the packed page it cut median idle physical footprint from 134.1 to 31.8 MiB on M4 Pro and from 201.3 to 35.7 MiB on M5 Max. It also raised lifetime peak to 228.9 and 344.0 MiB. Keeping the hot renderer cost less CPU time and process energy at the next interaction on both devices.

The M5 Max met all 192 first and subsequent local deadlines for the two bridge cases and resumed ordinary Metal drawing on every launch. On M4 Pro replacing the renderer immediately before idle missed 27 of 192. The bridge reduced that to **12 of 192**, including one eight-date sequence in which the first GPU result never took over. The hot controls missed none on either chip. The [predeclared wake checks](PLAN.md) passed on M5 Max only. A visible page needing an immediate response on both machines should keep the working renderer.

We preserved two overlapping pairs of GPU timing intervals on M4 Pro in block three. The second command started 108 µs before the reported end of the first in PE and 78 µs before in AE. The first version of the report incorrectly rejected these intervals. The current [auditor](report.py) checks completion ordering and counts the overlapping time once. No data were replaced or excluded. Thermal state was nominal in all M4 Pro launches and 38 M5 Max launches. The remaining 34 were fair.

## Movement and bytes

The control is the [Dream pass](../README.md) on the same GPU, for a 1,531 × 961 viewport over a 3,072-row period. A stores the full page and P stores the packed constant spans. Each of 1,215 positions in each representation was rebuilt from the CPU copy into a shared Metal texture. A Metal blit then read that texture into the ordinary output texture. Each channel was checked against a separate Q16 blend of the original Dream rows. The integer outputs also had to reproduce the same-source GPU digest. All CPU bytes passed. The two CPU paths produced **identical** images.

The GPU hardware filter and the exact CPU blend can round differently. The table reports integer matches and digest differences at the same requested position. CPU error is the maximum difference in physical pixels from the requested position as projected onto the two integer reference images. Δ measures the largest CPU versus GPU difference at one position. For every consecutive pair, compare a CPU image followed by the next GPU image. Lost counts identical digests on a changed request. Reverse counts wrong-direction position changes. Churn counts different digests on unchanged requests. The archive checker also tests the opposite switch.

| Source | Exact integers | Hash differs | CPU error px | Δ px | Lost | Reverse | Churn |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · A | 703 | 472 | 0.0035261 | 0.0039344 | 0 | 0 | 0 |
| M4 Pro · P | 703 | 472 | 0.0035261 | 0.0039344 | 0 | 0 | 0 |
| M5 Max · A | 703 | 472 | 0.0035233 | 0.0039431 | 0 | 0 | 0 |
| M5 Max · P | 703 | 472 | 0.0035233 | 0.0039431 | 0 | 0 | 0 |

The [small test](check.m) covers 476 more images. A reader held busy by the test rejects an attempted overwrite. An invalid priming request must fail without publishing the renderer. These cases use Metal validation. Timing and resource measurements run in new processes with validation disabled.

## Wakeup costs

H keeps the active renderer, E replaces it before the idle interval and B adds the shared texture path to that replacement. Each row contains twelve launches in balanced order. Each launch draws 32 warmup images, pauses for one second and receives the same next eight positions. The [earlier idle diagnostic](../idle/README.md) drained after every request. This test instead admits up to two outstanding commands. All eight deadlines are relative to the initial request and never move on a late wake. CPU frames must be finished before the deadline. GPU frames require both a returned submission and GPU completion. Each submission uses its assigned slot. An occupied slot can cost an opportunity. Skips and late outputs both count as misses.

| Case | First median ms | First worst ms | Later worst ms | First GPU worst ms | CPU frames | No GPU / 12 | Skips | Late | Misses / 96 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · AH | 0.628 | 1.432 | 2.257 | 1.432 | 0 | 0 | 0 | 0 | 0 |
| M4 Pro · AE | 4.639 | 104.670 | 106.131 | 104.670 | 0 | 0 | 7 | 6 | 13 |
| M4 Pro · AB | 1.286 | 35.663 | 34.401 | 1.196 | 24 | 1 | 0 | 7 | 7 |
| M4 Pro · PH | 0.661 | 1.342 | 6.078 | 1.342 | 0 | 0 | 0 | 0 | 0 |
| M4 Pro · PE | 7.964 | 67.729 | 64.562 | 67.729 | 0 | 0 | 7 | 7 | 14 |
| M4 Pro · PB | 1.257 | 13.304 | 24.097 | 20.807 | 18 | 0 | 1 | 4 | 5 |
| M5 Max · AH | 0.731 | 1.108 | 1.149 | 1.108 | 0 | 0 | 0 | 0 | 0 |
| M5 Max · AE | 6.522 | 7.707 | 1.272 | 7.707 | 0 | 0 | 0 | 0 | 0 |
| M5 Max · AB | 1.223 | 1.399 | 5.792 | 0.712 | 12 | 0 | 0 | 0 | 0 |
| M5 Max · PH | 0.742 | 1.287 | 1.222 | 1.287 | 0 | 0 | 0 | 0 | 0 |
| M5 Max · PE | 6.232 | 8.240 | 1.008 | 8.240 | 0 | 0 | 0 | 0 | 0 |
| M5 Max · PB | 1.019 | 1.310 | 1.574 | 1.463 | 13 | 0 | 0 | 0 | 0 |

Later worst is the largest duration from the original due date for any of the seven subsequent completed requests. First GPU is the first ordinary GPU request in each launch, measured from its own due date. No GPU counts launches where no ordinary GPU request was served. An unpublished scratch draw cannot satisfy that condition.

| Bridge | Median priming ms | Worst priming ms | Most CPU frames in one launch | First image missed | First GPU missed |
|---|---:|---:|---:|---:|---:|
| M4 Pro · AB | 5.317 | 53.497 | 8 | 1 | 0 |
| M4 Pro · PB | 7.224 | 16.502 | 2 | 1 | 1 |
| M5 Max · AB | 6.695 | 7.833 | 1 | 0 | 0 |
| M5 Max · PB | 6.304 | 8.950 | 2 | 0 | 0 |

Priming runs from the first request through the scratch draw's GPU finish. The first ordinary draw also depends on the worker handing ownership back. Supply a separate scratch surface. Here the app-owned destination is available while CPU output is in use.

### Process footprint

Warm, idle, active before CPU frames are released, after release and peak are median physical footprint in MiB. Extra is the requested mirror and both CPU textures including stride padding and row scratch. That storage already contributes to the process measurements. Saving is the median of paired reductions at idle against H for the same source. The decision requires at least 50% in **each pair**.

| Case | Warm | Extra | Idle | Active | After release | Peak | Idle saving |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · AH | 148.59 | 0.00 | 148.59 | 148.61 | 148.61 | 148.61 | 0.0% |
| M4 Pro · AE | 148.50 | 0.00 | 31.59 | 148.73 | 148.73 | 148.73 | 78.7% |
| M4 Pro · AB | 148.52 | 29.31 | 60.99 | 178.05 | 166.76 | 257.98 | 58.9% |
| M4 Pro · PH | 134.12 | 0.00 | 134.12 | 134.12 | 134.12 | 134.12 | 0.0% |
| M4 Pro · PE | 134.16 | 0.00 | 17.12 | 134.27 | 134.27 | 135.07 | 87.2% |
| M4 Pro · PB | 134.11 | 14.68 | 31.82 | 148.87 | 137.56 | 228.85 | 76.3% |
| M5 Max · AH | 215.55 | 0.00 | 215.58 | 215.58 | 215.58 | 215.58 | 0.0% |
| M5 Max · AE | 215.62 | 0.00 | 35.29 | 215.81 | 215.82 | 215.81 | 83.6% |
| M5 Max · AB | 215.57 | 29.31 | 64.65 | 245.08 | 233.80 | 373.00 | 70.0% |
| M5 Max · PH | 201.26 | 0.00 | 201.26 | 201.26 | 201.26 | 201.26 | 0.0% |
| M5 Max · PE | 201.28 | 0.00 | 20.97 | 201.35 | 201.35 | 201.38 | 89.6% |
| M5 Max · PB | 201.27 | 14.68 | 35.70 | 216.05 | 204.78 | 344.02 | 82.3% |

### Work per transition

All cells are medians over launches. Setup is the change from an active renderer to the selected idle state. Copy is the GPU part of taking the mirror and belongs to setup. Wake covers the original eight periods through any late drain. Prime GPU time is included in wake GPU time. Process energy is a separate estimate in mJ. Release CPU is measured after the eight-date window. A single short wake cannot establish a reduction in whole-GPU power or the break-even idle duration.

| Case | Setup ms | Setup CPU ms | Copy GPU ms | Setup mJ | Wake CPU ms | Prime GPU ms | Wake GPU ms | Wake mJ | Release CPU ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · AH | 0.001 | 0.003 | 0.000 | 0.000 | 1.179 | 0.000 | 0.887 | 1.857 | 0.001 |
| M4 Pro · AE | 0.978 | 1.022 | 0.000 | 0.073 | 4.761 | 0.000 | 0.848 | 11.914 | 0.002 |
| M4 Pro · AB | 6.295 | 5.919 | 0.267 | 14.286 | 6.354 | 0.199 | 0.818 | 16.333 | 0.269 |
| M4 Pro · PH | 0.001 | 0.002 | 0.000 | 0.000 | 1.081 | 0.000 | 0.864 | 1.696 | 0.001 |
| M4 Pro · PE | 1.263 | 1.300 | 0.000 | 0.081 | 5.349 | 0.000 | 0.817 | 11.556 | 0.002 |
| M4 Pro · PB | 5.776 | 5.466 | 0.059 | 11.381 | 7.085 | 0.132 | 1.995 | 15.057 | 0.298 |
| M5 Max · AH | 0.001 | 0.003 | 0.000 | 0.000 | 2.029 | 0.000 | 0.492 | 2.331 | 0.001 |
| M5 Max · AE | 2.137 | 2.187 | 0.000 | 0.120 | 7.775 | 0.000 | 1.328 | 17.189 | 0.002 |
| M5 Max · AB | 8.227 | 7.853 | 0.133 | 15.137 | 9.416 | 0.062 | 0.830 | 21.588 | 0.384 |
| M5 Max · PH | 0.001 | 0.003 | 0.000 | 0.000 | 1.929 | 0.000 | 0.774 | 1.917 | 0.003 |
| M5 Max · PE | 2.110 | 2.162 | 0.000 | 0.929 | 7.482 | 0.000 | 0.550 | 18.012 | 0.002 |
| M5 Max · PB | 8.478 | 8.174 | 0.035 | 11.907 | 8.614 | 0.068 | 0.548 | 18.995 | 0.344 |

## Integration

The [Metal pass](../README.md) accepts a prepared page. An optional [wake helper](DMWake.h) takes the same immutable object and can provide sampleable output on the first input. It assumes a colocated CPU and GPU with shared memory. It works for a destination consumed as a texture. A display drawable has a separate presentation path.

1. Finish outstanding GPU writes and ensure any prior readers have a valid lifetime. While the current queue is still available, a worker takes one copy with `[[DMWakePage alloc] initWithPage:page queue:queue]`. This blits the actual source pixels into a CPU-readable buffer. Packed pages keep the packed dimensions and the original immutable index table. The method waits on its worker only. If the page has changed, drop the prepared copy and keep the existing page and renderer together.
2. Allocate two `DMWakeFrame` objects with the same page and viewport height. They expose [buffer-backed Metal textures](https://developer.apple.com/documentation/metal/mtlbuffer/maketexture%28descriptor%3Aoffset%3Abytesperrow%3A%29) with the required row alignment. These are separate allocations from the renderer's target. Construct the standby renderer and a `DMWake` with an exclusive scratch target. Release the old renderer and its queue only when no current caller needs them. Use one owner to perform the transition. The benchmark performs this setup between interactions and charges the setup time separately.
3. On the first request, call `beginAt:inverted:` once. An already-created dispatch source wakes a worker. It submits one ordinary draw at the requested offset to scratch, waits for completion, retires the work and makes the renderer available with a release store. The caller does no waiting. Further calls cannot enqueue more warmups.
4. Until `readyRenderer` is non-nil, call `fillFrom:q16:inverted:` on a free CPU frame. It performs an exact blend in BGRA code values and expands any compact coordinates into the Metal buffer. Send this texture to the consumer only after filling it. If a command reads it, use `protectUntil:` with the last ordered reader before reuse. The frame declines a write while that reader is outstanding. Coordinate any independent readers separately. [CPU and GPU ownership](https://developer.apple.com/documentation/metal/synchronizing-cpu-and-gpu-work) is part of the caller's contract.
5. After the acquire load returns the renderer, draw the **latest** requested offset. If there is no new offset or content, leave the published result in place. The scratch image never represents a new request. Keep its storage separate from any output being sampled. Dispose of the helper and CPU frames outside the scrolling path after their last use. In a production owner tag the copy and standby renderer with the page generation. A changed generation invalidates a pending handoff. Retain the original through all uses. Never publish a stale generation after a new one.
6. A busy slot or late result still counts against the original deadline. A failed warmup sets `failed`. Discard the failed standby instance and arrange a replacement on a worker. The caller can continue using the CPU copy as long as its content remains valid. A failed allocation should leave the original renderer running. There is no automatic idle timer, background repaint or broker for multiple windows in this code.

The helper has no knowledge of input devices or physical presentation deadlines. It cannot write a framebuffer-only drawable or schedule a compositor transaction. Any downstream reader, synchronization, conversion pass and display update still cost time. This workload stops at the completed texture.

## Reproduction

Use the [Mac build instructions](../../lab/METAL.md). The small test also exercises busy readers, failed warmups, non-aligned dimensions and both orientations, with Metal validation and optional sanitizers.

```sh
python3 -B engine/wake/run.py

./build.sh
./engine/wake/test.sh --sanitize
./Metal.command wake audit
./Metal.command wake probe
./Metal.command wake time
```

The first command rechecks the saved rows. Each of the last three commands runs a separate component audit on the current device and uses the resulting hashes and positions. `audit` stops after validating both sources and all CPU images. `probe` adds one launch per method, excluded from any final decision. `time` includes the full schedule. For a different Mac, run `./Metal.command wake kit` and copy the printed directory intact. From its root run `./wake/Run.command results time`. Transfer `results` back and check it from a full checkout with the paths adjusted.

```sh
python3 -B engine/report.py path/to/results/reference --write
python3 -B engine/wake/run.py path/to/results/data --reference path/to/results/reference
```

[Plan](PLAN.md) · [Implementation](DMWake.m) · [Hardware harness](resume.m) · [Verifier](report.py) · [M4 Pro](m4) · [M5 Max](m5)
