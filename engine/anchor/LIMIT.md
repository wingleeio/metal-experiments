# Check whether a shorter horizon removes the hold regression

The first [anchor](PLAN.md) pulled some slow movement forward, exhausting the available distance early. On the development phases it introduced 24 longer holds when the event handler stayed available, and eight when it stopped. Of four variations, only limiting the remaining curve to 100 ms removed every added hold on that grid. This excludes long impulses, including ones intended to fill a 200 ms gap. The new limit is exploratory. The comparison already saw these phases.

Replay the four changes against the unchanged cadence control and retain all results. Apply the 100 ms limit alone on three other grids, with seeds 620167, 962477 and 804703. Each uses eight phases, five start offsets and the same four durations on both scripts. Evaluate both event-service conditions. Count each uninterrupted case once per phase. Keep accepted and visual endpoints separate. The original longer-hold, step, reversal and endpoint gates remain. Also report larger last steps and greater peak speed changes. Do not use a grid, delay, packet ID or specific content to select a rule.

If the rule fails, leave it out of the application and cost measurements. Keep all schedules as a reproducible counterexample. This is a native motion comparison only.
