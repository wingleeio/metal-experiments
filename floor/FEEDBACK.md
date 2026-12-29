# Can feedback tell us which step will jump?

This is a **retrospective** test on the measured [24 active-window pairs](REPORT.md#what-the-meter-saw-at-120-hz) and the later [latency comparison](LINK.md). We know the counts and distributions of transitions in both blocks. No frame is resubmitted, no alternate trajectory is generated and these are not new trials.

## Question

When selecting a position for this submission, can the app tell that one period of presentation lag is about to disappear? In the active-window comparison, the immediately preceding positive report arrived after both calls returned on all 324 such transitions. At least one earlier positive from the same run of extra lag was available by the sample on 294. That last statistic is hindsight. How often was the same clue present without a recovery?

## Fixed rules

Use the clock trajectory, original display link and nominal frequency. Compare three rules on the exact same opportunities.

* **Late** flags when the highest-indexed previous positive with feedback at or before the current sample had one period of lag.
* **Gap** flags if the current target is two periods beyond the preceding committed target. Both targets were available to the app.
* **Both** requires both conditions.

Use a 0.2-period tolerance around each integer just as in the transition table. Use earlier warmup submissions as potential evidence. Never use the current submission’s outcome to compute a flag. The sample time is an optimistic cutoff. The handler writes its timestamp before publishing the result to the presenter. Additional communication delay would further restrict availability.

## Scoring

Start after the first measured positive to avoid scoring an unobserved incoming transition. Score every subsequent measured submission, including those with zero presentation time. Count a recovery when two successive positive reports have one and then zero periods of lag, two target periods and one period of actual separation. Score it on the later **submission**. Reconcile the number with the independently derived `lower_transition` counts.

Keep the number of flags, hits, false alarms on positive and zero reports, recoveries missed, observations without previous feedback, precision and recall. Report each study separately. A flag on an unpresented update is an unsuccessful prediction. Its direct visual consequences are unknown. A flag on an ordinary positive could interfere with smooth motion. Do not apply a correction solely on the evidence of a high recall. The test covers these three simple rules on constant-speed content. It cannot rule out other information sources or show what a different scheduling policy would have displayed.
