# Separating time spent on the GPU from display cadence

The [first screen](data/index0/gaps.csv) produced 120 long intervals across 16 steady windows of the map path. All 120 were consecutive attempts with the later GPU work and present call already finished by the earlier presentation timestamp. In 55, the input event timestamps were also within 20% of a nominal period apart. We cannot observe the system latch point. On the [second screen](data/index1/gaps.csv) the same conditions applied to just three gaps.

## Change the timing request alone

Keep the dense static card group, full 1531 × 961 viewport, classic Metal map kernel, two drawables, paced input and serial demand worker unchanged. Use four matched launch blocks of three treatments per fixed 120 Hz display. Draw the order at the start of odd blocks with a fixed seed. Reverse that order on even blocks. Reuse the [contact, step, and safety criteria](SELECTED.md), count missing positions, and report onset and tail costs. Retain all launches. No browser is involved.

1. Ask to present immediately after scheduling.
2. Use [present at a specified time](https://developer.apple.com/documentation/metal/mtldrawable/present%28at%3A%29) on a grid derived from positive presentation feedback. For period `p` and a past anchor at most four periods old, choose the first boundary at least one period ahead of callback entry, less 250 μs. That tolerance keeps requests just inside the nominal boundary. Measured request lead will be between one and two periods minus that tolerance. Fall back to immediate presentation after idle. Record the actual anchor and request. No queue of future times, waiting for a display tick or backdating input.
3. Request a [minimum duration](https://developer.apple.com/documentation/metal/mtldrawable/present%28afterminimumduration%3A%29) of one nominal period.

No renderer change should be recommended on the basis of a higher count of successful submissions alone. Require at least the immediate path's clean windows, no more missing positions, large steps or contact errors on **both** displays and no loss of turn correctness. Report any cost in latency or resource use. The grid is a fixed-refresh experiment with a deliberately bounded lead. Its timestamps are requests. No CAMetalDisplayLink target or deadline is inferred.

## Test resource costs independently

Compare original linear Glide and the flat map kernel **directly**. Run 12 adjacent pairs per scene with reversed order on alternate rounds and an idle interval on either side. Only warm up the two participants. Both do 12,800 offscreen passes per block with classic Metal. Report paired CPU, GPU, gross GPU power and energy per pass. Keep idle corrections and order effects visible. This high-rate workload separates changes in render work from changes in presented frame count. Energy and time on screen require their own evidence.
