# Candidate lock

Frozen after the scheduling, rendering, counter, sampling and offscreen trials, before the validation matrix. The separate dual-window probe diagnoses shared timing only. It cannot select the candidate.

* Use a dedicated CAMetalDisplayLink, Metal 4, an immediate present request after signaling the drawable, one requested frame of latency, two outstanding submissions, three slots and three requested drawables. Do not change refresh mid-test. The CPU tail was substantially shorter than classic Metal. The measured miss-rate difference between the two default APIs was negligible. No independent-acquisition variant earned a direct Metal display deadline pass.
* Keep the ordinary retained instance path for the primary test. It stays close to the best observed loss rate among the paths with inexpensive submission and has fewer GPU indirections. Compare the packed representation separately as a resource-saving alternative. It used less content storage and less gross energy per draw under load. It did not establish a better on-screen loss rate. The fastest isolated draw is insufficient to select a presenter.
* For the known, regularly timestamped continuous test source with period T, evaluate at the display grid minus (T − L + 0.5 ms) with L = min(0.5T, 4 ms). The sampler only advances consistent velocity and clips extrapolation. Neither the actual path nor the velocity is available to it. Use the latest packet for discrete inputs. Real hardware event rates and gesture phases need separate validation.
* Evaluate the preset on both lists and untrained motion conditions. The same shape at 120 and 60 Hz is an intentional refresh-rate control. The obstruction case is a negative control. Keep a longer steady run separate. Do not substitute averages for the all-frame criteria or lower the rate to claim a 120 Hz pass.

This is a selection for testing. It is not a guarantee of smoothness. No further parameter selection will use the held-out results.
