# Reduce steady Metal work at identical image quality

The [endpoint study](../finish/COST.md) leaves only four draws to save per full gesture replay. Look for savings across the entire replay. Keep the layer out of the experiment after the [desktop interruption](../INCIDENT.md).

## Independent variables

1. Change the dispatch geometry in the Dream Metal encoder. Use the original 32 × 4 threads and test widths of 8, 16, 32 and 64 at 128 and 256 threads, plus 16 × 4 and 32 × 2 at 64. The [Metal guidance on threads and threadgroups](https://developer.apple.com/documentation/metal/creating-threads-and-threadgroups) motivates measuring these choices on hardware. Require a multiple of the actual SIMD width within the compute pipeline's thread limit. Use a nonuniform dispatch at the right and bottom edges.
2. Reduce the immutable index. Compare the current full-width map (M), [direct operations](../compact/README.md) (D) and a version that also shares identical rows (R). Do all work to build the tables outside the hot path. A lookup uses the document row, group of 32 horizontal pixels and lane within that group. Use full equality checks and handle the short last group. Refuse unrepresentable input. The static scene restriction of the original map still applies.
3. If none of those reduce work, retain the results and report what failed. Do not reduce precision, logical or physical resolution, refresh rate or event count. No additional full-page backing store.

## Screen and confirm separately

Use both page geometries. Use the same two [input archives](../compact/inputs.py) including submissions with no recorded presentation and the extra 801-wide boundary cases. Before considering a configuration, compare full-size BGRA pixels with the reference. Keep the exact tables, resource counts, shader and measurements. Reject any differences. Do not attribute faster results to a missing row, first-paint failure or reduced input.

* Screen geometry with repeated matched command batches, equal count and order of frame offsets, all variants warmed first. Run with validation off for timings. Take the median GPU time per pass over blocks. For a shared configuration, minimize the worse of the two ratios to the control. Prefer the smaller representation within 2% of the best score. This is exploratory selection. Measure the chosen configuration against the old map again with independent, order-balanced blocks. Report CPU setup and encoding separately.
* Recheck all images of the selected configuration. Use the original recorded spacing in fresh Metal 4 processes to compare one commit per update. Keep at least four paired trials per geometry. Include all feedback, failed trials and late starts. Report median paired changes, individual directions, CPU time, GPU time, GPU and submit P99, memory and gross device GPU energy. The system meter includes every client. Do not sum process estimates and whole-device counters. Stop on serious thermal state, invalid image, command or fence failure. Measure high-throughput energy separately if short per-command samples are noisy.
* A live change still needs a test of finger input, natural momentum, interrupts, actual presented images and wake after long idle on an isolated host. The controlled comparisons identify usable changes without giving any offscreen update credit for presentation.
