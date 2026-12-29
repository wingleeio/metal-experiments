# The effect of inserting a sample

The [first cost plan](COST.md) required identical hashes to the earlier manual controls, which sampled halfway between 120 Hz keys. The first nominal validation aborted on card sample 19. No meter had started. All 727 card images were retained. The manual and keyframed paths [matched each other](initial) at every nominal position. Eighteen images on **both** paths differed from the earlier half-period experiment.

For the fourth ending, one manual check of the same Q16 value, 34101801, produced three different hashes depending on the preceding sample. The [short diagnostic](initial/history.csv) contains the raw control positions and hashes. The projections were 400600930, 400600903 and 400600876 divided by 1140844827, spanning less than 0.00000005 physical pixels. The maximum per-channel error against the ideal byte blend was one in each case. This shows the dependence on the sample sequence in this configuration. It does not identify the cause.

## Revised gate before timing

Before launching any timing process, validate every nominal position on all three scenes against a separate integer reference, exactly as in the original hardware gate. Every integer image must still be exact and match the original hash. Allow the original maximum one-code fractional channel error and 0.004 px projection tolerance. Require exact digest equality between the manual and keyframe paths at **every identical nominal sample**. Keep every comparison against the earlier half-period stream and report the mismatch count separately. Do not conflate a frame taken after two half steps with a frame taken after a single full step. Keep the original trial schedule and endpoint checks unchanged.
