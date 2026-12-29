# What it costs to install movement on input

The purpose of moving the call earlier is to give Core Animation the movement while the app can still run. Both J and R make 1,222 layer changes. In this comparison they produced identical cached pixels. The [pause tests](../README.md) found that R could complete 26 of 32 stops on schedule during an interruption just before the sample, compared with zero for J. This experiment charges all the input calls with no injected pauses. It measures the cost and the time available to install the movement on the two Macs. No window or display link is used.

The resource saving comes mainly from reusing the page. Compared with the manual cache, R cost 2.31% more process CPU time on M4 Pro and 1.75% more on M5 Max. Compared with a subpixel redraw it saved 27.32% and 31.22%. With initial producer setup and the first page paint included, R still saved 26.32% CPU and 32.38% GPU on M4 Pro and 29.26% CPU and 25.69% GPU on M5 Max. Those additional costs exclude common compositor initialization and warm-up.

## Matched costs

Each percentage is the median of the **eight changes within matched blocks**. The count in parentheses is how often R used less. The last column requires CPU time, GPU time, whole-GPU power and end footprint to fall in the same block. Process energy is a separate estimate from process accounting. It cannot be added to the device reading.

| On input vs | CPU time | GPU time | End MiB | Peak MiB | Process energy | Whole-GPU power | All four |
|---|---:|---:|---:|---:|---:|---:|---:|
| M4 Pro · S | −27.32% (6) | −32.49% (7) | −32.69% (8) | −32.47% (8) | −38.36% (7) | −32.76% (6) | 4/8 |
| M4 Pro · B | +2.31% (4) | +6.04% (3) | −0.05% (5) | −0.75% (5) | +1.87% (4) | +14.53% (4) | 1/8 |
| M4 Pro · J | −0.20% (4) | +9.43% (3) | −0.08% (5) | −0.01% (4) | −11.59% (5) | +348.80% (3) | 2/8 |
| M5 Max · S | −31.22% (8) | −25.94% (7) | −34.69% (8) | −34.63% (8) | −27.99% (8) | −0.49% (4) | 4/8 |
| M5 Max · B | +1.75% (3) | −1.46% (4) | +0.15% (1) | +0.78% (1) | +10.61% (2) | +9.53% (4) | 0/8 |
| M5 Max · J | −3.24% (6) | −0.12% (4) | −0.07% (4) | +0.34% (2) | +8.14% (2) | +1.68% (3) | 1/8 |

## What the power meter saw

These are trial medians except in the last column. The last column divides total measured GPU energy by total measured time across all eight trials per renderer. It retains every observation. Medians calculated separately for each client can reverse the ordering of the paired changes.

| Client | CPU ms | GPU ms | End MiB | GPU mW median | GPU mW pooled |
|---|---:|---:|---:|---:|---:|
| M4 Pro · S | 677.8 | 239.2 | 226.6 | 151.0 | 212.6 |
| M4 Pro · B | 706.4 | 160.2 | 152.6 | 33.3 | 131.6 |
| M4 Pro · J | 673.8 | 159.8 | 152.6 | 34.6 | 85.2 |
| M4 Pro · R | 596.6 | 165.6 | 152.5 | 165.9 | 1,402.9 |
| M5 Max · S | 652.2 | 208.9 | 349.1 | 454.1 | 590.9 |
| M5 Max · B | 434.2 | 138.4 | 227.5 | 495.1 | 550.5 |
| M5 Max · J | 444.8 | 138.5 | 230.4 | 550.2 | 545.7 |
| M5 Max · R | 431.8 | 163.4 | 228.0 | 560.5 | 581.4 |

On M4 Pro, R used less whole-GPU energy than S in six trials. When S ran first R consumed 81.7 mW less in the median. When R ran first it consumed 108.1 mW more. The meter read **10.09 W** during R in block six. S was at 50.4 mW in that block. Across all R trials pooled power was 1.19 W higher. This fails the [predefined test](../../relay/OVERLAP.md). The meter cannot say which GPU clients were responsible.

On M5 Max, four of eight R measurements used less whole-GPU energy than S. Median power fell by 168.2 mW in one order and rose by 154.8 mW in the other. Pooled power fell by 9.56 mW. That fails the same test. All measurements had at least 96.6% meter coverage. All M4 Pro processes ended at nominal thermal state. On M5 Max five ended nominal and 27 fair. No trials were excluded. The [shorter interval test](../../balance/README.md) used J with sampled contacts.

## How much time did installation buy?

At 120 Hz in this script the 25 eligible inputs had 2.57 to 8.01 ms of lead. On M4 Pro R finished 199 out of 200 installations before their sample, with a median 6.90 ms remaining. In block six the handler for packet 67 started 7.36 ms after the scheduled delivery. It spent another 57 µs in the handler, missing its 7.09 ms opportunity by **328 µs**. J waits for the sample and so was already 183 µs past that date in the median. All 200 J installations finished after it. This comparison concerns when the installation could leave the application. The display has its own deadline.

On M5 Max R finished all 200 before the requested dates. The median remaining time was 6.90 ms, the least 0.55 ms. J finished a median 113 µs after the request. Only 199 of 200 R calls finished with at least a millisecond left on each Mac. A short observed lead can invalidate an optimization that would have been eligible under the scripted clock.

## Local response time

The first five columns are medians of the trial P99s in microseconds. Event measures host entry through return, including any layer change. Submit begins after obtaining a slot and ends at local host return. GPU is elapsed time under recorded Metal commands, with overlap removed. Sample to end starts at the requested sample time. Contact to end starts at the scheduled delivery of the newest contact visible in that sample, for 556 samples per trial. It includes the scripted wait for the next 120 Hz date. The last column counts all requested samples whose local GPU completion took more than 8.33 ms after their nominal dates.

| Client | Event | Submit | GPU | Sample to end | Contact to end | Over 8.33 ms / 9,720 |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · S | 1 | 884 | 409 | 1,879 | 9,390 | 29 |
| M4 Pro · B | 98 | 524 | 240 | 2,499 | 9,351 | 14 |
| M4 Pro · J | 105 | 530 | 218 | 2,364 | 9,830 | 12 |
| M4 Pro · R | 167 | 518 | 416 | 2,247 | 9,475 | 17 |
| M5 Max · S | 1 | 387 | 603 | 1,340 | 9,130 | 7 |
| M5 Max · B | 61 | 256 | 490 | 1,883 | 8,947 | 4 |
| M5 Max · J | 62 | 303 | 478 | 2,949 | 9,413 | 19 |
| M5 Max · R | 86 | 269 | 651 | 3,524 | 9,727 | 13 |

**All 13 late R completions on M5 Max** crossed one period between host submission and GPU start. The host was already 2.80–7.99 ms late getting to those samples. Six were direct contacts, four were partway through a running animation and three were manual momentum updates. None was the first sample of an installation. The compositor command intervals for those cases lasted at most 0.53 ms. This narrows down where the time went without identifying the competing work. B completed late four times, S seven and J nineteen. On M4 Pro R completed late 17 times, including seven cases already late on host arrival or behind the previous submission. S completed late 29 times.

[Every M4 Pro overrun](m4/overruns.csv) · [Every M5 Max overrun](m5/overruns.csv). These rows include arrival, submission, GPU start and GPU completion on the same clock. A late local completion cannot be counted as a dropped screen frame.

## What is being charged

The old test [sampled the latest packet](../../relay/paired/README.md). In this test the owner gets **all 1,129 events**, including all 796 direct contacts. A scheduled sample sees the newest such contact on 556 occasions. That leaves 240 direct changes the sampled test did not charge. The [predefined comparison](PLAN.md) uses the same inputs and 1,215 output positions, 1,531 × 961 physical pixels, two command slots, 120 Hz local sample dates and the same idle gaps. Each device ran eight blocks, 32 trials, 36,128 event deliveries, 38,880 compositions and 48,600 recorded Metal command intervals. Setup, a separate 4,860-image validation run and 16 warm-up samples per process are outside replay accounting.

| Client | Full viewport Metal draws | Layer changes | Momentum calls at sample time | Animations installed |
|---|---:|---:|---:|---:|
| S · redraw | 1,215 | 1,215 | 659 | 0 |
| B · manual cache | 0 | 1,455 | 659 | 0 |
| J · install at callback | 0 | 1,222 | 426 | 25 |
| R · install on input | 0 | 1,222 | 401 | 25 |

**S** accepts every packet and runs the same manual position filter as B. It paints the requested viewport with a 32 × 8 Metal kernel. The local compositor depends on its completion. The cache clients first paint one 18.02 MiB IOSurface and then change a parent transform. The prepaint lets them release the Metal producer. S retains its producer and two surfaces totaling 11.28 MiB. The process footprint and the explicit surface bytes answer different questions.

On both machines the three caches agreed byte for byte at every requested position. All 703 whole-pixel images matched S. Of 512 fractional positions, 472 differed from S. All samples were within one channel level of a linear blend and projected position error stayed below 0.00260 px. Text rasterization differed between OS builds. Compare image digests within a device.

The [input handler](Delivery.h) uses a single owner, absolute deadlines for the scripted test and an explicit flush for each layer change. R uses the same [selection rules](../Arrival.h) as the application. Each client has identical scheduled wake opportunities for deliveries and samples. In the app the run loop can batch transactions, skip callbacks and change cadence. These results cannot predict the number of AppKit wakes. The app does not run the replay timer.

The script determines eligibility and sample positions. The event logs record **actual** processing times on the host. A layer installation counts as early only when it has returned before the intended date, regardless of its scripted lead. An on-time flush does not establish that WindowServer could use that transaction at the next refresh. The [pause experiment](../README.md) separately measures how motion changes when the app cannot update the layers. This cost test does not inject stalls.

## Audit on another Mac

Use `python3 -B surface/arrival/cost/report.py` from the checkout to recheck the two matching kit manifests, build the input tapes, verify the images, timings and meter intervals and reproduce the paired results. The log validator has tests for missing events, a misdirected installation and a late return. The audit requires a C compiler, `patch` and Python 3.9 or newer.

[M4 Pro replays](m4/trials.csv) · [Paired changes](m4/changes.csv) · [Power test](m4/joint.csv) · [Installations](m4/install.csv) · [Late work](m4/late.csv) · [Meter](m4/energy.csv)

[M5 Max replays](m5/trials.csv) · [Paired changes](m5/changes.csv) · [Power test](m5/joint.csv) · [Installations](m5/install.csv) · [Late work](m5/late.csv) · [Meter](m5/energy.csv)

From the [build Mac](../../../README.md#build-on-a-mac) with the pinned Dream compiler, prepare a folder for a second Apple silicon machine. The kit has no window, application host or display link.

```sh
./build.sh
./surface/tile/build.sh
python3 -B surface/arrival/cost/package.py build/ScrollDelivery
```

Copy that folder to a Mac with macOS 26 or later and Command Line Tools. From the copied directory run one check at a time. The second command also runs the image checks. It requires the energy channels used by the [optional IOReport sampler](../../../lab/energy.m). Keep screen capture off. Use fresh directories for new runs.

```sh
./Check.command --out images
./Check.command --time --out measure
/usr/bin/python3 -B runcheck.py --verify measure
```
