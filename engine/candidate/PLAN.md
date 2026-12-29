# One readable texture with a shorter ending

The [texture-view comparison](../views/PLAN.md) cut active CPU and GPU work for an application that accepts read-only textures, at an extra 10–11 MiB per process. The [dispatch comparison](../../surface/arrival/dispatch/README.md) cut memory when a compute encoder wrote the output. Combine the two. Test the [0.4 px bounded ending](../finish/PLAN.md) on every arm, including its control, so a savings claim cannot come from changing motion.

Use the same complete 1,129-event script. Request images at all 1,215 original dates including the two extra requests after ending earlier. Keep the clocks and pressure identical to the original experiment. Re-evaluate every position with the new owner. Before an explicit end the trajectory must agree with the original guarded version G. No extrapolation. An actual application can sleep once the exact image is accepted. This harness forces the two extra calls.

| Client | Whole positions | Fractions |
|---|---|---|
| F | Draw | Draw |
| T | Compute | Compute |
| V | Immutable alias | Draw from prepared source |
| Q | Immutable alias | Compute from prepared source |

The contract is a sampleable BGRA8 texture and an optional same-queue dependency. All four paths must meet the whole-row and fractional image, movement, queue, and deadline criteria of [the view test](../views/PLAN.md). Require the same per-frame records within F/T and V/Q. Price the entire preparation and retain the per-command timings. Use the independent full-size GPU image oracle as well as all 3,072 integer starts. Also test non-aligned sizes and reversed wrap. Never treat an integer handoff with no GPU submission as a zero-duration GPU measurement. GPU P99 uses actual commands only.

The primary comparison is Q against F, with Q against T and V to separate the two decisions. Report all eight ordinary pairs and four stress pairs on M4 Pro and M5 Max. Compare CPU time, GPU time, process energy, memory, and total device energy. Require reductions in median CPU time, GPU time and end footprint and the existing power test (at least seven of eight lower energy, both order medians favor Q and lower pooled power) on each Mac. Also compare integrated energy only over complete meter intervals. Include every trial even when the shared GPU is busy. Count simultaneous wins. The local timing goal is under 0.1% original requests missed, no waits, and every ordinary run under 300 µs submission P99 and 500 µs GPU P99. A win in cost does not pass timing. Report exact stops and every skipped original separately. No claim of a physical display result, or of a benefit if a downstream client must draw again.
