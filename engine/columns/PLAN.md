# Can we remove the extra pass and keep the small page?

A read-only [texture view](../views/PLAN.md) can avoid integer draws when an application explicitly accepts that output. If another pass must read the result, a full-width draw directly into the destination is the more relevant control. The [compact component](../README.md) saves memory but reads two coordinates from a buffer in every fragment. Test whether to move that work to the vertex stage. A constant column here means a proven horizontal run in which **every** row has the same value across that run. Adjacent rows can differ. All glyph columns remain distinct.

Use one direct draw from an immutable page to the same 1,531 × 961 BGRA8 target, including vertical inversion and wrap, at each admitted position. Test four methods.

* F uses a full-width page and a filtered triangle.
* P packs both axes and indexes per fragment. Use a short-lived queue for the one-time paint here and on both column-only methods.
* L packs horizontal runs only and reads one column number per fragment.
* B uses the exact same page as L. One Dream instanced draw expands all constant strips and all contiguous one-to-one column runs. Pass integer offsets to the fragment stage. No per-fragment index load. No new geometry during interaction.

Require the exact image hashes and projection records of F on each GPU for both L and B. Verify all 3,072 possible integer starts, all 1,215 sample positions, and irregular widths, seam wrap, two orientations and unrepresentable inputs. Also report any image differences with P. Use the same fixed input, logical owner, nonblocking two-slot admission and end times as [the view experiment](../views/PLAN.md), including both submission return and real GPU completion. Preserve 8 normal and 4 stress phases per method and machine. Measure setup, peak, end, CPU, execution, process energy, whole-GPU energy and power, misses, exact stops and input age. Use the same 300 and 500 µs P99 tests on every ordinary run and the 0.1% aggregate timing limit. Compare L and B with F and P, and B with L. Use the same 7-of-8, both orders and pooled power rule. The smaller page earns a performance recommendation only for the dimensions in which it actually helps. A memory reduction alone does not demonstrate lower energy or better pacing.

This is an offscreen experiment. The consumer must be able to sample the source in its final pass. It cannot require a separate viewport texture as input.
