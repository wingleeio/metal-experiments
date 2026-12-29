# What was available at the next refresh deadline?

**The combined path delivered all 64 exact stops in the ordinary trials. Two gestures still had an additional hold.** One occurred on each GPU. The application had enough terminal time to catch up before reaching its exact target. Looking only at the last image would miss both events.

| Combined Q | Affected run | Where the gap appeared | Error on the held date | Gap between changes |
|---|---|---|---:|---:|
| M4 Pro | Block 1, third stop | [Tick 1331](../../engine/candidate/m4/late.csv) | 0.102 px | 8.33 → 16.67 ms |
| M5 Max | Block 3, first stop | [Tick 503](../../engine/candidate/m5/late.csv) | 0.202 px | 8.33 → 16.67 ms |

On M4 Pro entry itself came 11.81 ms after the requested date. The owner correctly declined an expired update. A ready texture alone cannot repair this delay if its handoff must still run on the same thread. The next local change covered 0.199 px.

On M5 Max the CPU returned 2.02 ms after the request. The GPU started 7.42 ms after the request and finished at 8.96 ms. The 8.33 ms cutoff had already passed. Under a newest-ready policy the next visible change in this local reconstruction was 0.382 px. The previous test checked the correctness of individual GPU images. It never established that all of them would be ready in sequence.

The [original plan](PLAN.md) covered three studies. The same checks also cover the eight subsequent trials [Ahead](../../engine/batch/PLAN.md), [Paint](../../engine/lean/PLAN.md), [Cadence](../../engine/entry/PLAN.md), [Edges](../../engine/edges/PLAN.md), [Ring](../../engine/ring/PLAN.md), [Output](../../engine/consume/PLAN.md), [Input](../../engine/contact/PLAN.md) and [Copy](../../engine/copy/PLAN.md). Each complete series contributes 48 processes per Mac, including the controls. The [capture inventory](../recordings.py) specifies the chips required for each trial. Partial runs never enter these tables.

## Calculation

1. For each original request and each otherwise idle date, consider all accepted poses through that date. Each command needs a valid CPU return and GPU completion, in either order. A CPU patch, read-only alias or previously completed result needs CPU return. Keep the newest eligible pose, even if an older command finishes later. Include skipped requests. Check the full-period counts against the separate admission verifier.
2. Look up the measured image hash and projected position for the chosen Q16 offset from that specific method and GPU. No screen position is inferred from the requested coordinates alone. Use a cyclic difference at the wrap. Both the ideal and reconstructed sequences use the same readbacks from the separate untimed validation. No new pixels are read in the cost runs.
3. Start 250 ms before the last delivered movement and continue through stable exact rest. Include a second, 400 ms window. A lost change is an unchanged image on a date when the ideal image should have changed. Compare the longest gap between changed hashes in each gesture, stopping at the last movement. A continued stationary endpoint does not lengthen the gap.
4. Count the first stable exact date relative to its own planned date. A delay is counted once per ending. The sensitivity rows apply 4 ms or 1 ms cutoffs to the same observations. The app made admission decisions for one full period. Only the cutoff changes here.

This is a local **availability model** with real GPU timings. It assumes a reader able to preserve the previous image. The test accounts for ordered output on GPU queues and synchronous CPU texture updates and does not time an additional reader, screen, swap or display link. The timing script includes a long cluster of delays on whole positions in the middle of a gesture. Use the [separate compositor study](../../engine/finish/HANDOFF.md) for interruptions at rest.

## Original cutoff and last 250 ms

Each line covers 9,720 original requests and 32 stops under ordinary conditions, or 4,860 requests and 16 stops under pressure. Misses count the full script. Different counts affected endings. Lost counts changed dates that became a hold. Longer counts endings in which the maximum gap grew. Later counts endings reaching exact rest later. Peak is the largest projected change in the measured window, in physical pixels.

| Study and code | GPU | Load | Misses | Different | Lost | Longer | Later | Peak px |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Combined · F | M4 Pro | normal | 19 | 2 | 5 | 2 | 0 | 0.504 |
| Combined · Q | M4 Pro | normal | 36 | 1 | 1 | 1 | 0 | 0.402 |
| Combined · F | M4 Pro | stress | 121 | 1 | 1 | 0 | 0 | 0.402 |
| Combined · Q | M4 Pro | stress | 86 | 0 | 0 | 0 | 0 | 0.402 |
| Combined · F | M5 Max | normal | 14 | 0 | 0 | 0 | 0 | 0.402 |
| Combined · Q | M5 Max | normal | 2 | 1 | 1 | 1 | 0 | 0.402 |
| Combined · F | M5 Max | stress | 122 | 1 | 1 | 1 | 0 | 0.402 |
| Combined · Q | M5 Max | stress | 69 | 0 | 0 | 0 | 0 | 0.402 |
| Ahead · Q | M4 Pro | normal | 39 | 2 | 3 | 2 | 0 | 0.801 |
| Ahead · P | M4 Pro | normal | 13 | 0 | 0 | 0 | 0 | 0.402 |
| Ahead · B | M4 Pro | normal | 24 | 0 | 0 | 0 | 0 | 0.402 |
| Ahead · Q | M4 Pro | stress | 83 | 0 | 0 | 0 | 0 | 0.402 |
| Ahead · P | M4 Pro | stress | 67 | 0 | 0 | 0 | 0 | 0.402 |
| Ahead · B | M4 Pro | stress | 77 | 0 | 0 | 0 | 0 | 0.402 |
| Ahead · Q | M5 Max | normal | 6 | 0 | 0 | 0 | 0 | 0.402 |
| Ahead · P | M5 Max | normal | 6 | 0 | 0 | 0 | 0 | 0.402 |
| Ahead · B | M5 Max | normal | 9 | 0 | 0 | 0 | 0 | 0.402 |
| Ahead · Q | M5 Max | stress | 60 | 0 | 0 | 0 | 0 | 0.402 |
| Ahead · P | M5 Max | stress | 60 | 0 | 0 | 0 | 0 | 0.402 |
| Ahead · B | M5 Max | stress | 60 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · F | M4 Pro | normal | 15 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · Q | M4 Pro | normal | 9 | 2 | 3 | 1 | 0 | 0.402 |
| Paint · L | M4 Pro | normal | 161 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · A | M4 Pro | normal | 6 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · F | M4 Pro | stress | 115 | 1 | 2 | 1 | 0 | 0.402 |
| Paint · Q | M4 Pro | stress | 63 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · L | M4 Pro | stress | 66 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · A | M4 Pro | stress | 65 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · F | M5 Max | normal | 8 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · Q | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · L | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · A | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · F | M5 Max | stress | 123 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · Q | M5 Max | stress | 60 | 0 | 0 | 0 | 0 | 0.402 |
| Paint · L | M5 Max | stress | 64 | 1 | 1 | 0 | 0 | 0.402 |
| Paint · A | M5 Max | stress | 64 | 0 | 0 | 0 | 0 | 0.402 |
| Cadence · F | M4 Pro | normal | 17 | 1 | 1 | 1 | 0 | 0.497 |
| Cadence · Q | M4 Pro | normal | 11 | 0 | 0 | 0 | 0 | 0.402 |
| Cadence · L | M4 Pro | normal | 18 | 0 | 0 | 0 | 0 | 0.402 |
| Cadence · A | M4 Pro | normal | 17 | 0 | 0 | 0 | 0 | 0.497 |
| Cadence · F | M4 Pro | stress | 120 | 1 | 1 | 1 | 0 | 0.402 |
| Cadence · Q | M4 Pro | stress | 71 | 0 | 0 | 0 | 0 | 0.402 |
| Cadence · L | M4 Pro | stress | 75 | 0 | 0 | 0 | 0 | 0.402 |
| Cadence · A | M4 Pro | stress | 69 | 0 | 0 | 0 | 0 | 0.402 |
| Cadence · F | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.402 |
| Cadence · Q | M5 Max | normal | 1 | 1 | 1 | 1 | 0 | 0.672 |
| Cadence · L | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.402 |
| Cadence · A | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.402 |
| Cadence · F | M5 Max | stress | 124 | 2 | 3 | 2 | 0 | 0.438 |
| Cadence · Q | M5 Max | stress | 60 | 0 | 0 | 0 | 0 | 0.402 |
| Cadence · L | M5 Max | stress | 60 | 0 | 0 | 0 | 0 | 0.402 |
| Cadence · A | M5 Max | stress | 62 | 0 | 0 | 0 | 0 | 0.402 |
| Edges · F | M4 Pro | normal | 1 | 1 | 1 | 0 | 0 | 0.402 |
| Edges · A | M4 Pro | normal | 17 | 1 | 1 | 1 | 0 | 0.402 |
| Edges · S | M4 Pro | normal | 1 | 0 | 0 | 0 | 0 | 0.400 |
| Edges · D | M4 Pro | normal | 0 | 0 | 0 | 0 | 0 | 0.400 |
| Edges · F | M4 Pro | stress | 116 | 0 | 0 | 0 | 0 | 0.402 |
| Edges · A | M4 Pro | stress | 66 | 2 | 2 | 2 | 0 | 0.402 |
| Edges · S | M4 Pro | stress | 109 | 1 | 1 | 1 | 0 | 0.400 |
| Edges · D | M4 Pro | stress | 109 | 0 | 0 | 0 | 0 | 0.400 |
| Edges · F | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.402 |
| Edges · A | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.402 |
| Edges · S | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.400 |
| Edges · D | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.400 |
| Edges · F | M5 Max | stress | 111 | 0 | 0 | 0 | 0 | 0.402 |
| Edges · A | M5 Max | stress | 68 | 1 | 1 | 1 | 0 | 0.402 |
| Edges · S | M5 Max | stress | 108 | 0 | 0 | 0 | 0 | 0.400 |
| Edges · D | M5 Max | stress | 110 | 0 | 0 | 0 | 0 | 0.400 |
| Ring · F | M4 Pro | normal | 4 | 0 | 0 | 0 | 0 | 0.402 |
| Ring · S | M4 Pro | normal | 2 | 1 | 2 | 1 | 0 | 0.400 |
| Ring · R | M4 Pro | normal | 2 | 0 | 0 | 0 | 0 | 0.400 |
| Ring · D | M4 Pro | normal | 2 | 0 | 0 | 0 | 0 | 0.400 |
| Ring · F | M4 Pro | stress | 114 | 0 | 0 | 0 | 0 | 0.402 |
| Ring · S | M4 Pro | stress | 108 | 0 | 0 | 0 | 0 | 0.400 |
| Ring · R | M4 Pro | stress | 108 | 0 | 0 | 0 | 0 | 0.400 |
| Ring · D | M4 Pro | stress | 108 | 0 | 0 | 0 | 0 | 0.400 |
| Ring · F | M5 Max | normal | 12 | 1 | 1 | 1 | 0 | 0.402 |
| Ring · S | M5 Max | normal | 1 | 0 | 0 | 0 | 0 | 0.400 |
| Ring · R | M5 Max | normal | 1 | 0 | 0 | 0 | 0 | 0.400 |
| Ring · D | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.400 |
| Ring · F | M5 Max | stress | 114 | 0 | 0 | 0 | 0 | 0.402 |
| Ring · S | M5 Max | stress | 109 | 0 | 0 | 0 | 0 | 0.400 |
| Ring · R | M5 Max | stress | 108 | 0 | 0 | 0 | 0 | 0.400 |
| Ring · D | M5 Max | stress | 108 | 0 | 0 | 0 | 0 | 0.400 |
| Output · F | M4 Pro | normal | 1 | 0 | 0 | 0 | 0 | 0.402 |
| Output · P | M4 Pro | normal | 0 | 0 | 0 | 0 | 0 | 0.402 |
| Output · B | M4 Pro | normal | 27 | 1 | 2 | 1 | 0 | 0.504 |
| Output · T | M4 Pro | normal | 7 | 0 | 0 | 0 | 0 | 0.400 |
| Output · F | M4 Pro | stress | 114 | 0 | 0 | 0 | 0 | 0.402 |
| Output · P | M4 Pro | stress | 115 | 0 | 0 | 0 | 0 | 0.402 |
| Output · B | M4 Pro | stress | 122 | 0 | 0 | 0 | 0 | 0.400 |
| Output · T | M4 Pro | stress | 115 | 1 | 1 | 0 | 0 | 0.665 |
| Output · F | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.402 |
| Output · P | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.402 |
| Output · B | M5 Max | normal | 3 | 0 | 0 | 0 | 0 | 0.400 |
| Output · T | M5 Max | normal | 0 | 0 | 0 | 0 | 0 | 0.400 |
| Output · F | M5 Max | stress | 127 | 1 | 7 | 1 | 1 | 0.800 |
| Output · P | M5 Max | stress | 110 | 0 | 0 | 0 | 0 | 0.402 |
| Output · B | M5 Max | stress | 117 | 0 | 0 | 0 | 0 | 0.400 |
| Output · T | M5 Max | stress | 118 | 1 | 2 | 1 | 0 | 0.400 |
| Input · F | M4 Pro | normal | 0 | 0 | 0 | 0 | 0 | 0.402 |
| Input · R | M4 Pro | normal | 0 | 0 | 0 | 0 | 0 | 0.400 |
| Input · I | M4 Pro | normal | 1 | 0 | 0 | 0 | 0 | 0.400 |
| Input · L | M4 Pro | normal | 1 | 0 | 0 | 0 | 0 | 0.400 |
| Input · F | M4 Pro | stress | 114 | 0 | 0 | 0 | 0 | 0.402 |
| Input · R | M4 Pro | stress | 108 | 0 | 0 | 0 | 0 | 0.400 |
| Input · I | M4 Pro | stress | 109 | 0 | 0 | 0 | 0 | 0.400 |
| Input · L | M4 Pro | stress | 108 | 0 | 0 | 0 | 0 | 0.400 |
| Input · F | M5 Max | normal | 13 | 1 | 1 | 1 | 0 | 0.402 |
| Input · R | M5 Max | normal | 1 | 0 | 0 | 0 | 0 | 0.400 |
| Input · I | M5 Max | normal | 9 | 2 | 2 | 2 | 0 | 0.400 |
| Input · L | M5 Max | normal | 2 | 1 | 1 | 1 | 0 | 0.400 |
| Input · F | M5 Max | stress | 116 | 0 | 0 | 0 | 0 | 0.402 |
| Input · R | M5 Max | stress | 108 | 0 | 0 | 0 | 0 | 0.400 |
| Input · I | M5 Max | stress | 108 | 0 | 0 | 0 | 0 | 0.400 |
| Input · L | M5 Max | stress | 108 | 0 | 0 | 0 | 0 | 0.400 |
| Copy · F | M4 Pro | normal | 4 | 1 | 1 | 1 | 0 | 0.402 |
| Copy · C | M4 Pro | normal | 14 | 0 | 0 | 0 | 0 | 0.402 |
| Copy · H | M4 Pro | normal | 7 | 0 | 0 | 0 | 0 | 0.402 |
| Copy · K | M4 Pro | normal | 3 | 0 | 0 | 0 | 0 | 0.401 |
| Copy · F | M4 Pro | stress | 114 | 0 | 0 | 0 | 0 | 0.402 |
| Copy · C | M4 Pro | stress | 136 | 2 | 3 | 2 | 0 | 0.402 |
| Copy · H | M4 Pro | stress | 121 | 0 | 0 | 0 | 0 | 0.402 |
| Copy · K | M4 Pro | stress | 117 | 1 | 1 | 1 | 0 | 0.401 |
| Copy · F | M5 Max | normal | 10 | 2 | 2 | 2 | 0 | 0.402 |
| Copy · C | M5 Max | normal | 2 | 0 | 0 | 0 | 0 | 0.402 |
| Copy · H | M5 Max | normal | 7 | 2 | 2 | 2 | 0 | 0.402 |
| Copy · K | M5 Max | normal | 10 | 1 | 1 | 1 | 0 | 0.401 |
| Copy · F | M5 Max | stress | 136 | 4 | 5 | 3 | 1 | 0.602 |
| Copy · C | M5 Max | stress | 115 | 2 | 2 | 2 | 0 | 0.402 |
| Copy · H | M5 Max | stress | 151 | 4 | 6 | 4 | 0 | 0.402 |
| Copy · K | M5 Max | stress | 168 | 2 | 2 | 1 | 0 | 0.401 |

See the [combined](../../engine/candidate/README.md), [ahead](../../engine/batch/README.md) and [paint](../../engine/lean/README.md) comparisons for the cost of the variants. The [cadence variant](../../engine/entry/README.md) has its own revised motion and a fresh control. The [edge trial](../../engine/edges/README.md) checks GPU and CPU filtering on the same movement. The [ring trial](../../engine/ring/README.md) compares full and viewport storage for that movement. [Output](../../engine/consume/README.md) includes the last GPU write. [Input](../../engine/contact/README.md) separately prices earlier publication. The [complete summaries](summary.csv) include the earlier view and column experiments as well as both windows and all three cutoffs.

Run `python3 -B lab/playout/report.py` with assertions enabled from the checkout to verify the tables. It checks the source image hashes, decompressed request fields, measured admissions and recorded log checksums. The unit cases include out-of-order completion, late host return, no initial image, a skipped date with recovery and exact deadline equality.

[Plan](PLAN.md) · [Verifier](report.py) · [Every ending](endings.csv) · [Each differing full-period position](positions.csv) · [Per-run counts](per_run.csv)
