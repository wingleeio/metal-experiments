# Why the sampled bands start and end on multiples of eight

The first validation aborted before any cost data was collected. The unaligned two-band card surface reproduced every original source byte, including the guards. CARenderer produced two channels one value too low at pixel (1007, 204) on both occurrences of integer offset 244. This point is inside a stretched region. In the direct source the sample and both adjacent columns have the same color.

The follow-up compared the entire target on the M5 Max at every integer y from 0 through 3,071, initially at 2×. The [saved error lists](alignment) give one row per offset with any mismatch. The last field counts differences larger than one channel value. A header by itself means the sweep found none.

| Interior bounds | Offsets with a difference on cards, two bands | Four bands |
|---|---|---|
| One guard column each side | 244 and 245 | 244 and 245 |
| Round inward to even columns after reserving guards | 241 | 241 |
| Round inward to multiples of eight after reserving guards | None | None |

This is empirical geometry selection. The evidence cannot identify where in the compositor the rounding occurred. Use the last rule for the complete motion check. It preserves at least one equal neighbor column on each side. A 96 px constant span can supply an 80 px interior in the most restrictive alignment. The four-band card source is 907 px wide after alignment, compared to 877 without it.

After selecting eight, the same sweep found no errors on 1× cards with two and four bands, 1440 × 900 list at 1× and 2× with two, and 801 × 127 list at 1× and 2× with one. The last two workloads have at most two qualifying regions. These cases are a check on different geometry. Other devices, viewports or transforms need their own evidence. Keep the stricter integer gate and the original physical-motion criteria for the timed test.
