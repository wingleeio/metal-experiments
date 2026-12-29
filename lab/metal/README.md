# Where did the local request miss?

The [audit](../late.py) starts with the archived command and receipt logs. It checks every normal request in [Direct](../../surface/arrival/direct/README.md), [Queue](../../surface/arrival/slots/README.md), [Encoder](../../surface/arrival/dispatch/README.md) and [Component](../../engine/README.md). Each study uses eight matched phases per method and device. No request appears twice even if retried. The first question is where one period ran out in the measured sequence. This classification does not assign blame to the scheduler, renderer or GPU driver.

The [failed requests](normal.csv) use milliseconds relative to each due date. The [attempt totals](boundaries.csv) retain every zero-miss method. A retry has its original miss counted once. The sample dates, input and tick numbers are local to each replay. No frame on this page has physical presentation feedback.

## One label per miss

* **Backlog.** The preceding attempt had already passed the current deadline before returning or declining.
* **Entry.** The current attempt started late, with the preceding one already out of the way. The separate `late_input` field records whether the last accepted input handler was itself unfinished at this request's deadline.
* **Gate.** The attempt began on time. Before a command was issued, no time remained.
* **Busy.** Both slots were still considered in use at admission.
* **Host.** Both the return from submission and the GPU start were late. Return is only an upper bound on the instant the driver accepted the work.
* **Queue.** The app returned on time. GPU execution started late.
* **GPU.** GPU execution began on time but did not finish within the interval.

## Repeatability under the same input

Each line below covers 9,720 requests. Blocks counts the number of eight processes with at least one miss. Worst is the largest miss count in one process. A high concentration in one run is a reason to repeat the comparison. F is the same full-page draw in three studies. D is the dictionary draw, X the packed-page draw, N the local compositor. M and Z use reusable buffers. T and K are compute, A and P use the component.

### M4 Pro

| Study and client | Misses | Blocks | Worst | Backlog | Entry | Gate | Busy | Host | Queue | GPU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct · N | 11 | 4 | 5 | 1 | 2 | 0 | 0 | 2 | 5 | 1 |
| Direct · F | 7 | 4 | 3 | 0 | 1 | 0 | 1 | 1 | 3 | 1 |
| Direct · X | 17 | 6 | 6 | 0 | 6 | 0 | 0 | 0 | 11 | 0 |
| Direct · D | 14 | 7 | 3 | 0 | 4 | 0 | 0 | 0 | 9 | 1 |
| Queue · D | 13 | 6 | 3 | 0 | 6 | 0 | 0 | 0 | 7 | 0 |
| Queue · X | 14 | 6 | 4 | 1 | 6 | 0 | 0 | 0 | 5 | 2 |
| Queue · M | 22 | 6 | 12 | 3 | 8 | 0 | 0 | 4 | 6 | 1 |
| Queue · Z | 9 | 4 | 3 | 0 | 6 | 0 | 0 | 1 | 2 | 0 |
| Encoder · F | 115 | 7 | 104 | 1 | 28 | 1 | 10 | 2 | 71 | 2 |
| Encoder · D | 416 | 6 | 236 | 19 | 87 | 3 | 30 | 27 | 236 | 14 |
| Encoder · T | 99 | 6 | 65 | 3 | 21 | 0 | 6 | 6 | 58 | 5 |
| Encoder · K | 110 | 6 | 44 | 10 | 20 | 1 | 3 | 4 | 68 | 4 |
| Component · F | 22 | 7 | 11 | 2 | 8 | 0 | 1 | 0 | 11 | 0 |
| Component · X | 33 | 6 | 14 | 3 | 8 | 0 | 2 | 7 | 12 | 1 |
| Component · A | 19 | 7 | 5 | 0 | 9 | 0 | 0 | 1 | 9 | 0 |
| Component · P | 17 | 5 | 7 | 2 | 5 | 0 | 0 | 0 | 10 | 0 |

### M5 Max

| Study and client | Misses | Blocks | Worst | Backlog | Entry | Gate | Busy | Host | Queue | GPU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct · N | 4 | 1 | 4 | 0 | 0 | 0 | 0 | 0 | 4 | 0 |
| Direct · F | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Direct · X | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Direct · D | 2 | 2 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| Queue · D | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| Queue · X | 4 | 1 | 4 | 0 | 0 | 0 | 0 | 0 | 4 | 0 |
| Queue · M | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Queue · Z | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Encoder · F | 21 | 2 | 19 | 0 | 0 | 0 | 3 | 1 | 13 | 4 |
| Encoder · D | 3 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 3 |
| Encoder · T | 10 | 3 | 7 | 0 | 0 | 0 | 0 | 0 | 8 | 2 |
| Encoder · K | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Component · F | 1 | 1 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| Component · X | 4 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 2 |
| Component · A | 8 | 3 | 6 | 0 | 0 | 0 | 1 | 0 | 7 | 0 |
| Component · P | 3 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | 3 | 0 |

## What was happening on the shared meter?

For each request, find the whole-GPU sample interval that includes the due date. Divide the interval's GPU energy in mJ by its duration in seconds. Gaps in the sample clock remain uncovered. These exploratory bins were chosen after observing power variation. They count requests, not independent power samples. A single interval typically contains several dozen requests. `active_pct` is the fraction of GPU state ticks outside the off category when available. Neither the device meter nor the state identifies another process.

The following table includes **all** normal requests across methods and studies, including requests with no covering interval in the device meter. The [source data](meter.csv) split the same bins by method. Fixed-rate tests, any induced change in power and unrelated work can all influence which bin a request lands in. Use the [time-balanced experiment](../../surface/arrival/guarded/README.md) for a direct energy comparison.

| Whole GPU | Requests | Misses | Skips | Miss rate |
| --- | ---: | ---: | ---: | ---: |
| M4 Pro · below 100 mW | 141,920 | 497 | 200 | 0.350% |
| M4 Pro · 100 to <1,000 mW | 2,245 | 126 | 62 | 5.612% |
| M4 Pro · 1,000 to <5,000 mW | 939 | 4 | 2 | 0.426% |
| M4 Pro · 5,000 mW or higher | 10,416 | 311 | 64 | 2.986% |
| M4 Pro · uncovered | 0 | 0 | 0 | — |
| M5 Max · below 100 mW | 0 | 0 | 0 | — |
| M5 Max · 100 to <1,000 mW | 112,530 | 52 | 5 | 0.046% |
| M5 Max · 1,000 to <5,000 mW | 29,813 | 0 | 0 | 0.000% |
| M5 Max · 5,000 mW or higher | 13,039 | 8 | 0 | 0.061% |
| M5 Max · uncovered | 138 | 1 | 0 | 0.725% |

## Check these numbers

Run `python3 -B lab/late.py` in a full checkout. The command needs Python 3.9+ and reads the saved logs only. For full validation of the underlying event, pixel and power data use each linked study's verifier.
