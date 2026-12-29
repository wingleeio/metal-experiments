# Reusing a Metal 4 frame slot

**Keep commit feedback on this path.** A shared event guarantees the required GPU ordering. It doesn't establish that the CPU will do less work.

## Result on M5 Max

Without counter commands, the event path cost more CPU time in 13 of 16 pairs and executed more instructions in 15 of 16. It also hides individual command errors. No repeatable drop in interrupt wakeups offset that trade. These are medians of **within-pair** changes, with the count of lower observations in parentheses. Negative means lower.

| B vs A, 8 pairs each | CPU time | Instructions | Process energy | Slot check through commit P99 | Whole GPU power |
|---|---:|---:|---:|---:|---:|
| List | +6.5% (2) | +6.5% (0) | +2.6% (3) | +2.2% (4) | −3.3% (4) |
| Cards | +4.2% (1) | +7.1% (1) | +4.0% (1) | +3.2% (3) | +1.8% (2) |

End footprint changed by less than 0.1 MiB in both paired medians. Total process CPU includes the replay driver and completion work. The critical path starts just before the slot check and ends after commit or the event signal. The median of the eight P99 values for this interval went from 91.2 to 97.4 µs on the list and from 92.8 to 98.9 µs on cards. No presentation or drawable time is included.

**Counter commands changed the workload.** Adding them to A increased CPU time 19.1% and 20.0% on list and cards. Process energy increased 29.4% and 33.9%. Both increases occurred in all 16 pairs. With counters enabled, D’s sum of GPU dispatch intervals was 52.9% lower than C’s on the list, with eight lower pairs. Cards showed a 0.3% difference with four lower pairs and an 11.2% higher GPU P99. The uninstrumented event path has no GPU duration sample. The measured counter result cannot be transferred to that path.

All 2,172 validation images matched the reference streams. The checker exercised both slots and checked the last image in each slot after each of 64 timed launches. The 69,504 submissions took 857.5 seconds over all measured intervals. There were two slot conflicts, both on uninstrumented cards with feedback. Two timer starts were later than one 120 Hz interval, 1,691 more than 1 ms late and none more than 100 µs early. Neither timer nor slot counts establish display success.

## What each method does

Each process uses one Metal 4 queue. Two preallocated command allocators have their own pinned argument tables, uniform slices and private destination textures. The only renderer is the [direct 32 × 8 kernel](../tile/README.md). Every method submits the same 1,081 list and 1,091 card positions from [the tapered finish](../finish/README.md). Methods differ in how the CPU checks for safe reuse.

* A uses a preinstalled handler per slot. The queue consumes a handler at each commit, so the host registers it on each submission. The handler writes the completion and error information before releasing the slot. The next update tries each slot without blocking.
* B commits without a handler, then signals a single [shared event](https://developer.apple.com/documentation/metal/mtl4commandqueue/signalevent%28_%3Avalue%3A%29) on the same queue with a strictly increasing value. Each new update reads the current event value once. It may reuse any allocator with a value at or below that number. This path does not supply the per-command timings or error feedback of A.
* C and D repeat A and B with [counter commands](Metal4.m.patch) on both sides of the compute encoder. The GPU executes extra timestamp writes. We resolve the heap after all work has drained and the timed accounting interval has ended. Conversion uses [the device's timestamp frequency](https://developer.apple.com/documentation/metal/mtldevice/querytimestampfrequency%28%29). These durations bracket the dispatch and may include synchronization. They have different boundaries from the whole-command feedback intervals. Missing timing data is left empty.

The [driver](timing.m) uses a one-shot timer per recorded commit time. Both arms pay the same timer overhead. This clock is exclusively for the offline measurement. When neither slot is ready, the test records a conflict and waits with a timeout to charge all of the work. The live app declines a submission when no slot is available. It never calls this driver.

[Plan](PLAN.md) · [Raw timings and environment](data) · [All pairs](data/changes.csv) · [Per-trial results](data/trials.csv) · [Median costs](data/summary.csv) · [Whole-GPU samples](data/energy.csv)

## Reproduce

The first command checks the archive. The remaining commands require an Apple silicon Mac with macOS 26+, Metal tools and the pinned Dream compiler. Use a fresh output path and keep other workloads quiet. No window or display link is created.

```sh
python3 -B surface/retire/report.py

./build.sh
./surface/tile/build.sh
./surface/retire/build.sh
python3 -B surface/retire/run.py build/new-events
python3 -B surface/retire/report.py build/new-events --write
```
