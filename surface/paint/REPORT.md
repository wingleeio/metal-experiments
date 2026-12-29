# A moving page with a late document

The list changes colors at 10 Hz. A separate serial queue generates a revision, checks that shape and ownership are unchanged, writes a 1,024-byte [palette](../../src/Pack.h) into a free slot, and publishes that generation. The display thread takes only a complete generation. Each command retains its slot until the GPU completes. Changes to unsupported geometry stay on the ordinary path. The indexed update test explicitly rejects the card generator because it changes geometry.

The 1440-wide list shares one 1,647,914-byte map across five slots. The measured GPU resources for the indexed path total 1,709,056 bytes versus 294,912 for the linear representation. The overall process footprint still fell by about 57 MiB once the queue was active. [Earlier queue controls](../../floor/REPORT.md#when-the-memory-saving-appears) explain why explicit buffer sizes alone miss this distinction.

## Constant speed

At 1,375 px/s each condition ran twice, in reverse orders, on the M5 Max's second 120 Hz display. Every complete 50 ms sleep allowed at least five distinct indexed positions to be sampled and committed during that sleep and later reported presented. The linear minimum was four. Actual median sleep lengths were 53.65 and 53.51 ms. [Protocol](PLAN.md) · [Producer intervals](data/clock/spans.csv) · [Counts](data/clock/during.csv)

| Requested sleep | At least two positions, linear / 140 | Indexed / 140 | Gaps linear / indexed | CPU ms linear / indexed | GPU ms linear / indexed | Whole GPU mW linear / indexed |
|---|---:|---:|---:|---:|---:|---:|
| 0 ms | — | — | 6 / 6 | 255 / 202 | 75 / 41 | 1,669 / 1,698 |
| 5 ms | 0 | 0 | 92 / 2 | 213 / 232 | 84 / 41 | 1,889 / 1,596 |
| 10 ms | 70 | 106 | 13 / 27 | 229 / 225 | 74 / 52 | 1,713 / 2,030 |
| 20 ms | 140 | 131 | 45 / 140 | 248 / 202 | 75 / 135 | 1,829 / 1,747 |
| 50 ms | 140 | 140 | 35 / 9 | 218 / 225 | 76 / 41 | 1,859 / 1,664 |

[Clock results](data/clock/summary.csv) · [Within-block changes](data/clock/change.csv). Gaps sum across both launches. Cost columns show median totals after warmup over about seven seconds. A 5 ms delay can fit between two callbacks. There were 75 indexed and 131 linear intervals with at least one positive position at 5 ms. For the long delays, the indexed path had 921 positive reports from 926 submissions inside the sleeps. There were 918 positive presentation timestamps inside those sleeps, including work submitted earlier. These counts answer different questions.

Across ten matched pairs the median change was −6.8% CPU time (lower in 8), −45.6% GPU time (9), −25.8% end footprint (10) and −7.3% whole-GPU power (7). Total clock gaps were 184 versus 191. One 20 ms indexed launch recorded 136 zero times, the repeat had one. This is evidence for independent movement during producer delays, with significant remaining misses. A sleeping producer tests independence from a late revision. It does not saturate the CPU.

## Gesture replay

**With the same scroll response, the indexed path cut process CPU time roughly 10% and end footprint 26% on both screens. Whole-GPU power did not fall.** Both versions ran the same 1,129 packets with the same Metal 4 queue policy, screen size and extended coast. Both received real delays during asynchronous color updates at 10 Hz. [Protocol](CONTACT.md) · [Input](../../lab/fixtures/continuous.csv)

| Pairs at 20 and 50 ms | CPU time | App GPU duration | Process energy per second | End footprint | Whole GPU power | Clean windows linear → indexed | Missing positions linear → indexed |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Display 0, eight](data/contact0/change.csv) | −10.1% | +1.7% | −8.8% | −25.8% | +1.3% | 16/32 → 16/32 | 83 → 72 |
| [Display 1, four](data/contact1/change.csv) | −9.8% | −45.4% | −10.6% | −25.8% | +1.9% | 15/16 → 14/16 | 0 → 1 |

Percentages are medians of within-block changes relative to linear. Each CPU and app GPU time covers the entire measured run, including rejected presentations. Power includes the other desktop work. CPU fell in 11 of 12 pairs, footprint fell in all 12. Whole-GPU power fell in four of eight pairs on display 0 and none of four on display 1. Display 1 has only two complete blocks. The [placement control](../placement/REPORT.md) also found a large difference in GPU time with the same shader across displays.

### What moved during a stall

Count a stall only if its actual sleep fits entirely in one of the four 800 ms sustained contact windows. For each path count distinct positions sampled and committed while the producer slept that later had a positive drawable time. A change to color alone does not count. The two-position test is independent of the size or spacing of subsequent steps.

| Screen and requested delay | At least two positions, linear | Indexed | Minimum distinct, linear → indexed | Median observed sleep ms, linear → indexed | Incorrect steps, linear → indexed |
|---|---:|---:|---:|---:|---:|
| [0, 20 ms](data/contact0/coasts.csv) | 122/124 | 122/124 | 1 → 1 | 22.34 → 22.75 | 2 → 6 |
| 0, 50 ms | 120/120 | 120/120 | 3 → 5 | 51.89 → 52.70 | 8 → 10 |
| [1, 20 ms](data/contact1/coasts.csv) | 62/62 | 62/62 | 2 → 3 | 22.67 → 22.85 | 0 → 0 |
| 1, 50 ms | 60/60 | 60/60 | 6 → 6 | 52.43 → 52.66 | 0 → 1 |

In every one of the 180 long stalls, the indexed path submitted at least five distinct positions with subsequent presentation feedback. Both paths reached the exact destination in all 48 stops per path. A second test counts actual presentation times inside each sleep, which can include work submitted earlier. Each long sleep contained at least four of those timestamps. These checks establish continued movement through long delays. The step errors and the shorter delays with only one position remain failures. [Display 0 timestamps and counts](data/contact0/stalls.csv) · [Display 1](data/contact1/stalls.csv)

**WindowServer crashed during the tenth launch on display 1.** The cause is unknown. The paired results use the first eight complete launches on that display. The [unmatched ninth launch](data/contact1/trials.csv) remains in the raw tables. Six subsequent launches never ran. [Interruption record](../INCIDENT.md)

To audit the saved results use `python3 -B surface/verify.py` from the repository root. `./Review.command` opens the separate five-way card comparison offline. Keep live experiments off a work machine.

## Pixel correctness

The [hardware check](pixels.m) compares every output channel with the independently generated linear version for 12 generations, eight offsets, three widths and both Metal APIs. It also changes a source shape to verify rejection, checks that updating one slot leaves the others untouched and requires actual image changes between generations. All 2,203,308,288 compared bytes agreed on each of the [M4 Pro](pixels-m4.csv) and [M5 Max](pixels-m5.csv). A generation update costs about 8–10 µs median on the producer in the clock runs. Preparation happens after the injected delay.
