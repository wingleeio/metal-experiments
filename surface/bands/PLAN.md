# Can a smaller Metal image drive the same display-sized layer?

The [retained viewport](../composition/README.md) removed foreground Metal redraws but spent 18.02 MiB on a 1531 × 3074 IOSurface. In a preliminary scan of painted rows on this Mac, four wide runs on the card page and two on the list had identical colors across their width at every row. Try detecting such spans directly in the immutable Dream drawing commands. Never scale a glyph. Do not assume either page's content, padding or physical width.

Keep all fill boundaries and glyph cells, with one equal column on either side of each collapsed region. Keep two columns in its center. Reduce at most four regions at least 96 px wide. Draw the narrowed geometry directly into a single IOSurface without first painting the full page. Restore each region by scaling the two center columns horizontally. Keep the placement and shared transform in physical pixels. If an input is not eligible, use the existing cache or the ordinary renderer.

## Checks before timing

1. Exercise detection and lossless geometry reduction at multiple widths, with glyphs crossing possible boundaries and with invalid input. Compare complete reconstructed source pixels with a separate retained classic Metal image, including both vertically overlapping guards.
2. Compare the final Metal output of CARenderer with the [unchanged schedule](../composition/PLAN.md) and the original cached output. Test all 1,091 tapered card frames and the original integer script. Include the list, the wrap, both directions and fractional samples. Reject changed integer pixels, new stuck offsets, position error above 0.004 px or any channel difference over two from an ideal blend. Retain full hash differences at fractional positions. Check both 1× and 2× backing.
3. Keep the eligibility decision outside any per-frame code. Use the same manually updated transform, refresh schedule, queue fence, final image check and meter as the original cache. Do not vary motion to get a lower cost.

## Cost

Time a full replay on the M5 Max with four arms per block. Use eight balanced blocks and the phase rotation of the composition experiment. Use 830 integer images from the retained Metal render pass (A), 1,091 cached tapered images with no compression (B), with up to two regions (C) and with up to four (D). Check CPU, end and peak footprint, process energy, whole-GPU power, setup and response tails. Compare each candidate with B and the original A. Report all arms. Charge every compositor call. No private GPU time estimate from a serial wall interval.

A smaller texture alone is insufficient if the extra layers cause more CPU work or draw more power. Check source bytes separately from active and startup process footprint. Reassess the recommendation using the measured tradeoffs. The local compositor and waits differ from the window system. No live trials.
