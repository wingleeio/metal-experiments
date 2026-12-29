# Presentation test interruption

On macOS 26.4, during the second display's [changing-list experiment](paint/CONTACT.md), the benchmark reported losing the WindowServer event port. The host diagnostic report recorded WindowServer terminating with `EXC_BAD_ACCESS / SIGSEGV` on a display-presentation queue in QuartzCore. WindowServer restarted. The surrounding desktop session was interrupted. The diagnostic report remains private.

**The cause is unresolved.** The incident occurred during the tenth launch, `colors50-03`, with indexed Metal 4, independent color publication and an injected document delay. The crashing process was serving the entire desktop. The stack does not attribute the fault to a specific client or establish that changing any of those parameters prevents it. No attempt was made to reproduce the failure. No subsequent live presentation tests were run.

The benchmark child stopped producing results and was terminated. The power sampler stopped. Its last energy samples are retained. A missing trace cannot be graded as a completed or zero-cost launch. The [interruption record](paint/data/contact1/interruption.json) and [original four-block schedule](paint/data/contact1/environment.json) preserve what actually ran.

* Nine of 16 launches completed. The first eight form two complete blocks and contribute to the paired comparisons.
* The ninth, `linear50-03`, appears in [trials.csv](paint/data/contact1/trials.csv) and the per-gesture tables. There is no matching measurement. Its results stay outside the paired tables.
* The tenth produced no result. Six later launches never started. The separate [two-display comparison against Scroll](baseline/PLAN.md) also never started. The [five-way card replay](baseline/REPORT.md) completed earlier and is identified separately.

## How to inspect the results

Use `./Review.command` or `python3 -B surface/verify.py` from the repository root. Both operate on saved files. `./Smooth.command` defaults to the offline review. A separate [review-only package](../lab/REVIEW.md) contains no native renderer.

Treat live presentation code as experimental. Avoid running it in a work session or with unsaved work. Existing lab scripts that run live windows are for isolated test sessions. The default offline review is a precaution. There is no verified fix for the desktop interruption.
