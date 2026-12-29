# Cut page memory without changing an output byte

**Use L when the final pass can read the prepared page and the plain page costs too much memory.** L kept the full-width control’s image on both GPUs at all 1,215 requested positions. It saved 11.85 MiB on M4 Pro and 11.71 MiB on M5 Max, comparing median end footprints. B also matched the images, but its 55 strips did not buy a repeatable advantage over one lookup per fragment. Packing both axes (P) saved another 2–3 MiB and changed two fractional hashes on each GPU, within the stated tolerance.

For M5 Max both L and B delivered all 9,720 ordinary requests per method. Their median paired GPU time **rose** 8.4% and 8.6% against the full page, respectively. Look at the pairs for that comparison. A difference between two separate medians can give a different sign under changing load. The worst ordinary GPU P99 exceeded 500 µs for all four methods. On M4 Pro L missed 18 ordinary requests, B missed 30 and F missed 31. None of the alternatives passed the whole-GPU power test. The M4 Pro meter ranged into tens of watts while the device was shared. The exceptionally large percentage changes below describe that meter. They cannot be attributed to this shader.

The [read-only view experiment](../views/README.md) addresses a different case, where the app can accept a texture directly on a whole-row request. Adding a second full-screen pass to sample that texture can cost more than drawing from the page once.

## How to sample a packed column

F draws one triangle from the original full-width texture. P compresses both axes and reads a 16-bit lookup for each coordinate in its fragment shader. L and B use the same packed horizontal texture. These two retain every vertical row, including a wrap guard. This trades roughly 2.6 MiB for simpler addressing.

* L stores one 16-bit source column number for every original x.
* B walks the same sorted cut points once. For a wide span containing a single repeated column, it binds that column as constant. It joins consecutive one-to-one columns into a single translated region. A [four-vertex instance](DMColumns.metal) passes the offset or constant to the shader. The 462 stored columns in this example give 55 instances in one draw.
* Pixels in glyph masks remain independent. Never infer that a run is constant from a few matching samples. [The preparation code](../../surface/arrival/direct/Coordinates.h) uses all edges and masks in the display list. A change invalidating that proof needs another page generation.

[DMColumns](DMColumns.h) takes a fully prepared BGRA8Unorm texture with an extra row repeating row zero. Keep the source immutable until all submitted work finishes. Build the pipeline and bindings once. The encoder must use a distinct single-sample BGRA8Unorm color target at the declared physical width and height with default scissor and viewport. A successful call ends the encoder and leaves submission to the caller. The header specifies which party ends it on failure. Both paths use the original `scroll_encode` from [Dream](../../src/scroll.dream). A short-lived queue paints the compact page. That queue is released before the first draw. Storage counts the source plus any coordinate or instance buffer, excluding the destination.

## Run

Use `./Metal.command columns audit` for a fresh validation on a [configured Mac](../../lab/METAL.md). `./Metal.command columns time` adds the 48 paced trials. After `./build.sh` run `./engine/columns/test.sh --sanitize` to cover 1,547 small images, including a one-instance identity mapping, irregular runs, both orientations and seam crossings. Run `python3 -B engine/columns/report.py` to check the archived data without submitting GPU work.

## What the experiment measured

Eight matched ordinary blocks and four pressure blocks ran on each Mac. Each method received 1,129 input packets, followed the same guarded movement as its controls and faced 1,215 requested dates per launch. Methods occupied each launch position equally often within each workload. The pressure trace includes recorded entry delays and separate 5, 10, 20 and 50 ms intervals during which both dynamic slots are unavailable. All timing ends at an app-owned sampleable texture. The benchmark reuses the same writable destination on an ordered GPU queue. A consumer retaining writable outputs needs its own storage and synchronization contract. Nothing here verifies a window or a physical refresh.

The audit checked all 3,072 integer starts per client and per Mac, then read back every requested position. It requires exact integers, at most one channel code of fractional blend error, less than 0.004 physical px of absolute projected error and no lost or reversed movement. Instances counts rectangles for an instanced draw or one for an unsplit image. Changed counts hashes that differ from F. Pair error is the largest difference between two measured positions. Absolute error is against the mathematical position. Two small errors of opposite signs can have a larger pair difference.

| Method | Instances | Source MiB | Integers | Changed | Absolute px | Pair px |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 1 | 18.016 | 703 | 0 | 0.002597 | 0.000000 |
| M4 Pro · P | 1 | 3.509 | 703 | 2 | 0.002597 | 0.001176 |
| M4 Pro · L | 1 | 6.128 | 703 | 0 | 0.002597 | 0.000000 |
| M4 Pro · B | 55 | 6.125 | 703 | 0 | 0.002597 | 0.000000 |
| M5 Max · F | 1 | 18.016 | 703 | 0 | 0.002597 | 0.000000 |
| M5 Max · P | 1 | 3.540 | 703 | 2 | 0.002597 | 0.001176 |
| M5 Max · L | 1 | 6.190 | 703 | 0 | 0.002597 | 0.000000 |
| M5 Max · B | 55 | 6.188 | 703 | 0 | 0.002597 | 0.000000 |

### Cost of ordinary motion

Entries are medians per launch except command counts, which are totals, and whole-GPU power, which is pooled across the eight runs. GPU time is the union of measured command intervals. Process energy comes from `ri_energy_nj`. The device meter covers **every client of the GPU**. Do not add these two energy counters. Peak means the lifetime high-water mark before final readback. End means the process footprint at the end of the timed interval. Every launch uses a new process.

| Method | CPU ms | GPU ms | Process mJ | End MiB | Peak MiB | GPU mW | Commands |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 329.25 | 190.57 | 111.39 | 148.79 | 151.05 | 3487.44 | 9701 |
| M4 Pro · P | 242.72 | 260.42 | 132.11 | 134.21 | 135.34 | 13482.47 | 9714 |
| M4 Pro · L | 282.70 | 144.48 | 120.03 | 136.94 | 138.22 | 3881.40 | 9713 |
| M4 Pro · B | 370.91 | 145.87 | 89.78 | 137.38 | 139.60 | 1027.91 | 9711 |
| M5 Max · F | 282.55 | 119.58 | 347.39 | 216.02 | 216.09 | 654.31 | 9713 |
| M5 Max · P | 288.83 | 134.83 | 310.43 | 201.76 | 201.76 | 583.94 | 9720 |
| M5 Max · L | 290.91 | 86.82 | 329.23 | 204.31 | 204.32 | 528.27 | 9720 |
| M5 Max · B | 295.96 | 112.87 | 321.61 | 204.82 | 204.93 | 475.30 | 9720 |

Setup includes queue and pipeline preparation. Paint includes the one-time GPU preparation commands. Ready means footprint after preparation. The last columns add these costs to the active work per launch before taking the median. Instrument checks, warmup and validation are outside these totals.

| Method | Setup ms | Setup CPU ms | Paint GPU ms | Ready MiB | CPU incl. setup ms | GPU incl. paint ms |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 46.562 | 16.546 | 0.220 | 96.337 | 345.937 | 190.717 |
| M4 Pro · P | 47.272 | 16.515 | 0.047 | 90.626 | 259.594 | 260.443 |
| M4 Pro · L | 45.781 | 15.643 | 0.093 | 93.298 | 299.000 | 144.562 |
| M4 Pro · B | 43.786 | 14.833 | 0.091 | 93.282 | 385.665 | 145.965 |
| M5 Max · F | 45.794 | 22.268 | 0.110 | 129.290 | 303.957 | 119.691 |
| M5 Max · P | 45.548 | 21.407 | 0.039 | 139.641 | 310.086 | 134.866 |
| M5 Max · L | 45.667 | 22.384 | 0.053 | 142.141 | 313.015 | 86.878 |
| M5 Max · B | 45.993 | 21.459 | 0.053 | 142.243 | 316.370 | 112.923 |

### Changes within pairs

Each percentage is the median of eight paired changes. The number in parentheses is how many of the eight were lower. Four counts blocks with lower CPU, GPU, end memory and device GPU power together. With timing counts that subset with no increase in missed requests. A relative improvement alone cannot establish an absolute deadline pass.

| Pair | CPU | GPU | End MiB | Peak MiB | Process mJ | GPU mW | Four | With timing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F → P | −29.6% (6) | +30.0% (3) | −9.8% (8) | −9.4% (7) | +19.4% (3) | +3596.5% (2) | 1 | 0 |
| M4 Pro · F → L | −14.5% (6) | −4.2% (5) | −8.0% (8) | −8.0% (8) | +43.6% (4) | +46.8% (3) | 2 | 2 |
| M4 Pro · F → B | −0.7% (4) | +2.2% (4) | −7.7% (8) | −7.6% (8) | −3.7% (5) | +10.9% (3) | 1 | 1 |
| M4 Pro · P → L | +38.1% (3) | −27.6% (5) | +2.0% (0) | +2.2% (1) | −9.8% (4) | −91.9% (5) | 0 | 0 |
| M4 Pro · P → B | +30.7% (2) | −43.3% (7) | +2.4% (0) | +2.3% (1) | −7.4% (4) | −92.7% (6) | 0 | 0 |
| M4 Pro · L → B | +9.3% (2) | +8.5% (3) | +0.3% (1) | +1.0% (3) | −11.6% (4) | −39.0% (6) | 0 | 0 |
| M5 Max · F → P | −1.9% (4) | −1.0% (5) | −6.6% (8) | −6.6% (8) | −7.7% (5) | −1.1% (5) | 1 | 1 |
| M5 Max · F → L | +1.4% (4) | +8.4% (3) | −5.4% (8) | −5.4% (8) | −0.7% (4) | −9.6% (4) | 1 | 1 |
| M5 Max · F → B | +1.5% (2) | +8.6% (3) | −5.2% (8) | −5.2% (6) | −9.9% (5) | −21.9% (6) | 0 | 0 |
| M5 Max · P → L | −0.1% (4) | +1.4% (4) | +1.2% (0) | +1.3% (0) | +1.3% (3) | −2.0% (5) | 0 | 0 |
| M5 Max · P → B | +1.7% (4) | +11.3% (2) | +1.5% (0) | +1.6% (0) | +2.4% (3) | −3.1% (6) | 0 | 0 |
| M5 Max · L → B | −0.7% (6) | +5.9% (3) | +0.3% (1) | +0.3% (2) | −0.7% (4) | +1.2% (3) | 0 | 0 |

### Whole-GPU energy

The [meter](../../lab/energy.m) runs as a separate process using private IOReport counters, with no elevated privileges. Each launch uses only complete measurement intervals inside the timed region and requires at least 80% coverage. The power rule requires lower estimated GPU joules in at least seven of eight blocks, a negative median power change in both launch orders and lower pooled power. The estimate applies measured power to the entire timed region. The adjacent column just sums measured joules for the covered intervals. The two power deltas use those same two denominators. The order columns are median changes, split by whether the left or right method ran first. All power changes are in mW.

| Pair | Estimated lower | Measured lower | Left first | Right first | Pooled Δ | Covered Δ | Power |
|---|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F → P | 2 | 2 | +12127.78 | +11824.54 | +9995.03 | +9975.97 | Fail |
| M4 Pro · F → L | 3 | 3 | +233.22 | +200.04 | +393.96 | +341.18 | Fail |
| M4 Pro · F → B | 3 | 3 | -8.27 | +2.81 | -2459.53 | -2498.38 | Fail |
| M4 Pro · P → L | 5 | 5 | -11818.35 | -6223.60 | -9601.07 | -9634.79 | Fail |
| M4 Pro · P → B | 6 | 6 | -11821.73 | -15213.13 | -12454.56 | -12474.35 | Fail |
| M4 Pro · L → B | 6 | 6 | -454.10 | -20.14 | -2853.49 | -2839.55 | Fail |
| M5 Max · F → P | 5 | 5 | -138.05 | +84.52 | -70.37 | -69.60 | Fail |
| M5 Max · F → L | 4 | 5 | -132.31 | -81.43 | -126.04 | -126.22 | Fail |
| M5 Max · F → B | 6 | 6 | -83.32 | -217.74 | -179.02 | -178.64 | Fail |
| M5 Max · P → L | 5 | 5 | -2.30 | -135.13 | -55.68 | -56.62 | Fail |
| M5 Max · P → B | 6 | 6 | -9.93 | -96.59 | -108.65 | -109.04 | Fail |
| M5 Max · L → B | 3 | 3 | +4.99 | -81.03 | -52.97 | -52.43 | Fail |

### Deadlines and missing work

For timing, the two P99 columns show the **worst run** on ordinary input. Submission includes admission and CPU handoff. GPU P99 counts only real commands. Due P99 is the median of per-run P99 times from scheduled request to availability. Availability requires both submission return and any GPU completion. An accepted image with no command is ready on return. A miss is an omitted or late **original** request, even if recovered. Skips are included. Stale checks the newest completed position independently of whether a request was skipped. The test requires every run under 300 µs CPU and 500 µs GPU, fewer than 0.1% misses in total and no waits on the update path.

| Method | CPU P99 µs | GPU P99 µs | Due P99 µs | Miss / 9,720 | Skip | Stale | Stress / 4,860 | Skip | Stale | Ordinary |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| M4 Pro · F | 414 | 2518 | 2602 | 31 | 19 | 31 | 130 | 115 | 130 | Fail |
| M4 Pro · P | 368 | 2218 | 1783 | 13 | 6 | 13 | 116 | 109 | 116 | Fail |
| M4 Pro · L | 312 | 2424 | 2096 | 18 | 7 | 16 | 163 | 134 | 163 | Fail |
| M4 Pro · B | 884 | 3071 | 1983 | 30 | 9 | 30 | 116 | 109 | 116 | Fail |
| M5 Max · F | 186 | 1406 | 1679 | 11 | 7 | 11 | 120 | 110 | 120 | Fail |
| M5 Max · P | 141 | 585 | 1041 | 1 | 0 | 1 | 112 | 108 | 112 | Fail |
| M5 Max · L | 177 | 1480 | 1286 | 0 | 0 | 0 | 123 | 109 | 122 | Fail |
| M5 Max · B | 154 | 838 | 983 | 0 | 0 | 0 | 112 | 108 | 112 | Fail |

The five numbers in each cell separate requests that had expired at the decision, lacked a free slot, returned too late, started on the GPU too late, or finished late after a timely start. A late return takes precedence over GPU timing. These boundaries identify which stage had already consumed the time, without assigning blame for background load.

| Method | Ordinary by stage | Stress by stage |
|---|---|---|
| M4 Pro · F | 17 / 2 / 2 / 9 / 1 | 65 / 50 / 4 / 10 / 1 |
| M4 Pro · P | 4 / 2 / 2 / 5 / 0 | 61 / 48 / 0 / 6 / 1 |
| M4 Pro · L | 7 / 0 / 2 / 9 / 0 | 83 / 51 / 6 / 19 / 4 |
| M4 Pro · B | 7 / 2 / 7 / 12 / 2 | 61 / 48 / 2 / 4 / 1 |
| M5 Max · F | 6 / 1 / 1 / 3 / 0 | 62 / 48 / 0 / 5 / 5 |
| M5 Max · P | 0 / 0 / 0 / 1 / 0 | 60 / 48 / 0 / 2 / 2 |
| M5 Max · L | 0 / 0 / 0 / 0 / 0 | 61 / 48 / 1 / 13 / 0 |
| M5 Max · B | 0 / 0 / 0 / 0 / 0 | 60 / 48 / 0 / 4 / 0 |

### Four exact stops per ordinary run

For each leg measure from the timestamp of the last source movement to the first local result at its exact target, after accepting that packet. Entries are medians per leg, worst stop across all 32 and the number that missed their first scheduled exact request. The last two columns are medians of per-run percentiles, in microseconds, from the latest direct source event represented by a successful request to texture availability. The request miss counts above include unavailable images.

| Method | Leg 1 ms | Leg 2 ms | Leg 3 ms | Leg 4 ms | Max ms | Misses | Contact P50 | Contact P99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · F | 50.55 | 38.22 | 50.75 | 38.23 | 51.98 | 0 | 8818 | 10179 |
| M4 Pro · P | 50.70 | 37.81 | 50.71 | 38.07 | 51.08 | 0 | 8489 | 9807 |
| M4 Pro · L | 50.56 | 38.12 | 50.51 | 38.08 | 50.93 | 0 | 8810 | 10157 |
| M4 Pro · B | 50.61 | 38.17 | 50.68 | 38.34 | 51.85 | 0 | 8878 | 10392 |
| M5 Max · F | 50.67 | 38.10 | 50.67 | 38.19 | 50.73 | 0 | 8787 | 9750 |
| M5 Max · P | 50.67 | 38.18 | 50.68 | 38.12 | 51.30 | 0 | 8876 | 9257 |
| M5 Max · L | 50.67 | 38.17 | 50.69 | 38.19 | 51.69 | 0 | 8967 | 9258 |
| M5 Max · B | 50.72 | 38.18 | 50.70 | 38.18 | 50.81 | 0 | 8966 | 9264 |

[Plan](PLAN.md) · [Verifier](report.py) · [M4 Pro per-run data](m4/trials.csv) · [M5 Max per-run data](m5/trials.csv) · [M4 Pro exact stops](m4/ends.csv) · [M5 Max exact stops](m5/ends.csv) · [M4 Pro late requests](m4/late.csv) · [M5 Max late requests](m5/late.csv)
