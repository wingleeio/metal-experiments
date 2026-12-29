# Charge the redraw and the final Metal reader

**On M5 Max, G retained every ordinary image change, used 46.2% less CPU time and 31.6% less GPU time than redraw.** Its process energy fell 39.7% and peak footprint fell 35.0%. Whole-GPU power did not pass the [paired check](m5/meters.csv). All four paths exceeded the GPU P99 goal.

Every path ends with Core Animation rendering a real 1,531 × 961 image to an application-owned Metal texture. S updates the viewport with a Dream GPU draw first. G installs a full-size Metal-prepared page once, C installs the same pixels from the [direct page fill](../page/README.md), and D installs four narrower bands with the same direct fill. The retained paths update contact promptly and let the layer animation move already-received momentum. All use the [cadence rule](../entry/README.md). There is no screen, drawable pool or system presentation in this experiment.

## Cost during a replay

The [summary](m5/summary.csv) gives medians across eight balanced ordinary launches, with one application process per launch. GPU time uses the union of active command intervals. The redraw includes both commands and doesn't double count any overlap. The power column pools whole-device energy over the intervals covered by the meter, including other GPU clients. The ready memory before warm-up only covers preparation to that point.

| Method | CPU ms | GPU ms | Process mJ | Peak MiB | End MiB | Pooled GPU mW |
|---|---:|---:|---:|---:|---:|---:|
| S redraw | 484.2 | 195.7 | 763.6 | 348.7 | 348.7 | 443 |
| G cached | 260.2 | 135.9 | 521.0 | 226.8 | 226.7 | 468 |
| C direct fill | 235.1 | 175.4 | 473.4 | 226.6 | 226.6 | 482 |
| D compact | 271.8 | 188.1 | 537.5 | 222.2 | 219.9 | 664 |

Calculate [within-block changes](m5/delta.csv) before taking the median. The result can differ from a ratio of the table medians. Versus S, all eight G and C runs cut CPU, peak memory and process energy. G lowered GPU time in seven and C in eight. In ordinary runs, S issued 9,720 application draws plus the compositor work. The others issued zero application redraws while scrolling. **All four still paid the final GPU cost.**

C used about 23 MiB before warm-up and peaked at 227 MiB during the run. The GPU-prepared page had a much higher startup cost and a similar peak after composition. D saved only 4.4 MiB of peak memory relative to C once the renderer was active. D had higher pooled power and used more CPU in the table. A smaller source did not guarantee cheaper scrolling. The local compositor lives in this process, so these numbers cannot be read as the footprint of a window client using WindowServer.

Whole-GPU energy decreased in only five of eight S → G pairs. The order medians were +28.7 and −7.7 mW. Both meter channels showed a rise in pooled power. The same ordering problem occurred on S → C. [All pairs](m5/paired.csv) are retained, including power failures. There is no credible claim of lower GPU power for the layer rewrite in this series.

## What reached the deadline

Each row contains 9,720 ordinary and 4,860 interrupted requests. CPU and GPU entries are the **worst per-launch P99** in ordinary runs. [Motion](m5/paths.csv) uses the most recent eligible full-image readback at each local deadline. A hold is a repeated image where the requested image changed. The [exact stops](m5/ends.csv) time the end of the application and reader work since the source event. None missed the scheduled exact deadline. Outliers earlier in the gesture still matter.

| Method | Ordinary misses | Interrupted misses | Held changes ordinary / interrupted | CPU µs | GPU µs | Slowest ordinary stop ms |
|---|---:|---:|---:|---:|---:|---:|
| S | 3 | 113 | 2 / 0 | 401 | 2,321 | 50.77 |
| G | 0 | 112 | 0 / 0 | 267 | 1,388 | 51.02 |
| C | 1 | 114 | 1 / 2 | 283 | 1,410 | 51.37 |
| D | 0 | 112 | 0 / 0 | 322 | 1,487 | 51.00 |

In [C block two](m5/late.csv), the handler for tick 54 entered just 18 µs after the scheduled time. It returned 14.412 ms after that date. This produced a hold and a peak speed change of 4.25 px per tick against the intended 3. G and D preserved the 3 px maximum in both conditions. In S block six three late requests clustered at ticks 68, 70 and 71. GPU work started too late. All methods remained below the 0.1% ordinary miss threshold. No method sustained the GPU target of 500 µs in every launch.

## Verification

[All 1,215 images](m5/pixels.csv) per method passed the integer, fractional, projection, direction and final digest checks. G and C were byte-identical. D differed at 186 fractional positions and S at 377. Each stayed within one channel level and below 0.00260 physical pixels of absolute projected error. The [plan](PLAN.md) fixes the budget and workload. [Source generation](prepare.py) and [the recorded checksums](m5/environment.json) identify the implementation.

```sh
./Metal.command composed audit
./Metal.command composed probe
./Metal.command composed time
python3 -B engine/composed/report.py
```

The first three commands need an Apple silicon Mac and the [build environment](../../lab/METAL.md). The final command reconstructs the archived analysis from the request tape, readbacks, Metal timestamps, return times and power intervals. It needs the Mac compiler to verify the movement code. Nothing here opens a test window.
