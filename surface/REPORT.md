# Making the last pixels move for less

**Use `./Review.command` for the [direct Scroll comparison](baseline/REPORT.md) from the repository root.** It reads the saved traces offline. A [WindowServer crash](INCIDENT.md) interrupted a later changing-list test. Its cause is unknown. Keep live experiments off work desktops. [Review kit](../lab/REVIEW.md) · [Study plan](PLAN.md) · [Full stopping results](stop/REPORT.md)

**Replacing draws of overlapping primitives with a direct lookup of each pixel's owner saved about 59 MiB of process footprint in motion.** On dense cards it cut GPU command time by almost two thirds. Distributing the last small momentum increments over more frames cut the worst pause between changed images from 158 to 25 ms on two 120 Hz displays. It increased the number of images drawn. It also left more distance temporarily outstanding in parts of the coast.

**The list missed more finger positions in the extended run.** Whole-GPU power went up in some runs. There is no across-the-board winner. `Scroll.command` and `Glide.command` still reproduce the two reference paths. The results describe repeated, bounded Dream scenes on Apple hardware. No comparison to the smoothness or efficiency of a browser or another framework follows from them.

## First isolate the cost of the renderer

The [first protocol](PLAN.md) has 108 fresh processes on an M5 Max. The list is 1440 × 900 on display 0. Cards are 1531 × 961 on display 1. Both report fixed 120 Hz at 2×. The same 1,129 scheduled input samples exercise a start, direction change, catch, sustained contact and four stops. No external app receives input. Six blocks per screen use the same cases in paired forward and reverse order. **Map** here uses the shorter settling response. **Extended** is tested separately below.

| Scene and path | Clean windows / 24 | Missing positions | Step errors | Process CPU ms | App GPU ms | End / peak MiB | Whole GPU mW |
|---|---:|---:|---:|---:|---:|---:|---:|
| List, integer | 12 | 124 | 214 | 295 | 411 | 218 / 218 | 868 |
| List, Glide | 9 | 93 | 246 | 363 | 493 | 223 / 223 | 875 |
| List, map | 7 | 108 | 110 | 288 | 484 | 164 / 164 | 907 |
| List, surface¹ | 13 | 104 | 103 | 242 | — | 31 / 159 | 899 |
| Cards, integer | 3 | 177 | 495 | 269 | 102 | 221 / 221 | 1,153 |
| Cards, Glide | 11 | 94 | 194 | 299 | 155 | 225 / 225 | 1,551 |
| Cards, map | 18 | 3 | 3 | 268 | 53 | 166 / 166 | 1,247 |
| Cards, surface¹ | 18 | 14 | 11 | 222 | — | 32 / 160 | 1,326 |

¹ Only the synchronized left column has presentation feedback for the surface path. See [what the GPU measured](#what-the-gpu-measured). The first three rows of each scene cover the whole drawable.

[View list measurements](data/contact0/summary.csv) · [View cards measurements](data/contact1/summary.csv). Counts are totals. Time is the median total per replay including quiet intervals, about 13.4 s, after warmup. Memory and power are medians of launches. Start times, peak footprint, P99s, CPU and DRAM readings when available, unreported, zero and late presentations are retained. Each of the four 800 ms windows requires 96 positive reports, the correct input phase, a step within one physical pixel plus a fixed-point unit, and regular timing including boundaries. A window can have both missing positions and step errors. Adding these columns would double count.

Compare each implementation with Glide **in its own block**. A median of ratios can differ from the ratio of two medians.

* On [cards](data/contact1/paired.csv), map cut CPU per positive report 13.1%, GPU time per report 65.4%, end footprint 26.2% and whole-GPU power 7.8%. They fell in 5, 6, 6 and 5 of the 6 pairs respectively. Total CPU and app GPU times fell 8.8% and 64.9%.
* On the [list](data/contact0/paired.csv), the reductions were 8.6% CPU per report and 26.4% footprint. GPU time per report was within 0.02% and whole-GPU power rose 6.3%. A denser page saving more GPU time fits the change from drawing more overlapping geometry to a bounded lookup per pixel. The displays and workload also differ.
* Across these two and the [irregular input](data/mixed1/summary.csv), each path reached 64 of 64 exact stops. The integer version had 100 momentum steps over a physical pixel. All three fractional variants eliminated those large steps on these fixtures. Waiting for the next small packet still left long gaps. The [next experiment](stop/REPORT.md) addresses that separately.
* At [constant speed on the list](data/clock0/summary.csv), map missed 234 nominal intervals versus 306 for Glide. On [cards](data/clock1/summary.csv) the counts were 16 versus 14. The [timing sweep](wake/README.md) shows why a fast wake or an isolated perfect run is insufficient for a default.
* In [eight static controls](data/idle0/summary.csv), there were zero display callbacks and zero submissions after warmup. The split presentation thread recorded no run-loop wakes. The main event loop for the surface variant still woke. The map's static footprint was 115 MiB versus 86 for Glide. The in-motion savings do not carry over to every idle state.

## What the GPU measured

[Dream](../src/scroll.dream) builds the test scene. [Packing](../src/Pack.c) and shader compilation happen before scrolling. [Metal](../src/scroll.metal) evaluates the visible rows at a Q16 offset, including fractional coverage. The presenter samples recent input without waiting for a document generation. When two same-direction direct samples arrived together, [the bounded rule](../src/Cadence.h) can choose the older sample for one tick. It is a real observed position. Record the additional age. A reversal bypasses that choice.

The lower-memory [surface path](../src/Surface.h) paints once with Metal into an [IOSurface-backed texture](https://developer.apple.com/documentation/metal/mtldevice/maketexture%28descriptor%3Aiosurface%3Aplane%3A%29). Two layers share the image and overlap guard rows. The presentation code updates a transform and a one-pixel-wide visible Metal drawable with [transaction presentation](https://developer.apple.com/documentation/quartzcore/cametallayer/presentswithtransaction). A similar [IOSurface use in Chromium](https://chromium.googlesource.com/chromium/src/%2B/HEAD/ui/accelerated_widget_mac/ca_renderer_layer_tree.h) gives precedent for the representation. Test support on the target OS. No per-frame application GPU command buffer is measured in this mode. WindowServer still composites the page. The edge timestamp does not establish when the other pixels reached the panel.

[CARenderer tests](check.sh) checked 255 whole images per machine on [M4 Pro](data/pixels-m4.csv) and [M5 Max](data/pixels-m5.csv), including the wrap and one-row crop. Every integer position matched. Fractional positions stayed within one 8-bit channel value. These checks test appearance independently of timing.

The [equal-work study](cache/README.md) compares six GPU representations across both Macs at high throughput. It includes 1,228,800 offscreen passes. A private prepainted texture helped the M4 Pro, especially on cards. Its extra 17–18 MiB bought little on the M5 Max. Always check that finding again in a real window.

## Holding motion identical

The [recorded-position comparison](compact/README.md) also feeds every submission from two extended runs into four Metal implementations with equal input, including retries and zero presentation times. Two new kernels share repeated 32-pixel groups. The smallest table used just 428 KiB on cards. End process footprint only fell about 1 MiB against the original map. The experiment measures texture rendering on the M5 Max with no presentation or scrolling window.

## When the content changes

The [document queue test](paint/REPORT.md) shares the shape index across revisions and writes a 1 KiB palette in each free generation slot. It compares a precisely timed clock and a sequence of flicks with new content and injected document delays. The [two-display experiment](placement/REPORT.md) shows how much screen location changed both timing and power even at a fixed drawable size. For the steady-state test, changing which screen showed the same content had more effect on command time than changing that content.

## Accounting and replay

GPU durations sum application command timestamps, including work for frames later reported unpresented. CPU time comes from the process. The process energy estimate and the [whole-device GPU counter](../lab/energy.m) have different scopes. The latter includes unrelated applications and compositing. Do not add them. The report uses complete meter intervals within each timed launch, requires at least 80% coverage, and estimates energy by multiplying their mean power by elapsed time. No idle baseline was subtracted. Small paired samples and substantial load changes limit inference. Reported presentation time is a drawable timestamp. No camera or sensor measured panel light.

For a data-only audit use `python3 -B surface/verify.py` in the repository root. It checks archived sources, fixture hashes, measurement order, raw traces, power coverage, slot accounting and regenerated tables. For the historical renderer use a detached worktree at `c85bbeb`. Build following [the root instructions](../README.md#build-on-a-mac), then `./lab/build-tools.sh`. Use the commands below on an awake, visible desktop without screen recording. Set the screen number for your machine. Every run needs a fresh output directory.

```sh
python3 surface/bench.py contact build/cards --cards --screen 1
python3 surface/report.py build/cards
python3 surface/bench.py contact build/list --screen 0
python3 surface/report.py build/list
./surface/check.sh
```

Repeat with `clock` on both screens, `mixed` on the cards and `idle` on the list. Use the current [report code](report.py) to regenerate the expanded tables from older traces. The [portable kit](../lab/KIT.md) also compares all five paths on a single local gesture and keeps those inputs on the machine.
