# Same pixels on two Apple GPUs

**The 32 × 8 direct kernel produced the same images as the original Smooth renderer. It lowered card GPU time in 11 of 12 paired runs, and end footprint in 24 of 24 pairs.** The memory saving was about 0.6–0.7 MiB per process. The list result did not generalize across GPUs. Neither CPU time nor GPU power fell consistently at the recorded gesture spacing.

These are texture-only measurements on an M5 Max (macOS 26.4) and an M4 Pro (macOS 27.0.1). Neither test acquired a drawable. The [original live results](../baseline/REPORT.md) and [timing replay](../finish/README.md) address movement separately. The [existing desktop interruption](../INCIDENT.md) remains unresolved.

## One application change at a time

| Path | Kernel and group size | Positions on list / cards |
|---|---|---:|
| A | Original Smooth map, 32 × 4 | 1,083 / 1,093 |
| B | Direct operations, 32 × 8 | 1,083 / 1,093 |
| C | Direct operations, 32 × 8 with the tapered finish | 1,081 / 1,091 |

A and B process identical offsets at identical recorded due times. C changes two terminal sequences on each page. It removes a draw only after an exact endpoint at a positive recorded opportunity, with the same input and document generation. Neither schedule drops work simply because an original presentation was missing. The renderer receives a decoded Q16 value. The timed interval excludes input delivery, motion decoding, the window system and presentation costs.

The direct kernel stores the drawing operation for each group of 32 adjacent pixels. A group with several materials references a shared vector of operations. A pixel can resolve a solid color with a single table load. A mixed cell indexes its operation directly. The [builder](../compact/Dictionary.h) and [kernel](../compact/kernels.metal) keep fractional glyph sampling and edge arithmetic intact. The [Dream change](scroll.dream.patch) varies the two threadgroup dimensions, leaving the shader grid at exact physical resolution. The [classic](Renderer.m.patch) and [Metal 4](Metal4.m.patch) encoders call those Dream entry points. The underlying scene is static, opaque and eligible for the existing span representation.

## How the dispatch was selected

The [exploration plan](PLAN.md) covered three index representations and ten nonuniform dispatch shapes. Before timing them, classic Metal rendered every position on both pages plus 56 boundary inputs for each shape. Each of the 22,320 reference images was compared byte for byte against three alternate paths. No mismatches occurred. The [screen data](screen) includes the full image-stream hashes, actual SIMD width, threadgroup limits and all timing blocks.

We then measured six blocks per combination and page. All paths were warm. Each block used every original offset in order, with batches of at most 16 on a shared queue. We minimized the worse of the two page GPU-time ratios and used the smaller table within 2% of that minimum. GPU time per pass for the selected kernel fell from 27.0 to 22.7 µs on the list and from 25.2 to 23.4 µs on cards. The screen only selects a candidate.

| Representation | List index | Card index | Best shape | GPU time vs original on list / cards |
|---|---:|---:|---|---:|
| Original map | 1,647,914 B | 1,500,936 B | 16 × 16 | −10.1% / −3.4% |
| Direct operations | 959,488 B | 843,264 B | 32 × 8 | −15.9% / −6.9% |
| Shared rows | 602,236 B | 497,664 B | 16 × 16 | +2.4% / +4.3% |

The [row builder](Rows.h) shares complete rows after translating owner IDs to operations. It compares every operation before reusing an index. The [extra row lookup](rows.metal) saved more table space and was slower on both pages. See [all 30 results](screen/ranking.csv), including the original 32 × 4 dispatch as the reference.

## Independent confirmation

The [confirmation plan](CONFIRM.md) exercised all six orders of A, B and C per page in fresh processes. Each used one Metal 4 commit per update, prebuilt argument tables, two private BGRA output textures and completion-controlled slot reuse. It also verified 6,636 full-size reference images per machine through four paths. A and B had identical output hashes on each Mac. Between the machines the output hashes differed at every recorded gesture position. Local agreement includes a separate linear renderer. This test does not identify the source of the between-system raster differences.

Changes below are the median of six paired percentage changes within each machine and page. Parentheses count pairs favoring B. The ratios of the unpaired medians can differ substantially. Negative percentages mean less time, power or memory.

| B vs A | CPU time | GPU time | GPU P99 | Process energy | Whole GPU power | End MiB |
|---|---:|---:|---:|---:|---:|---:|
| M5 Max list | −3.6% (4) | −22.2% (4) | −9.1% (5) | +1.1% (3) | +0.7% (2) | −0.5% (6) |
| M5 Max cards | −0.8% (4) | −41.6% (5) | −39.3% (4) | −2.9% (5) | −3.9% (4) | −0.4% (6) |
| M4 Pro list | +0.3% (3) | +1.4% (3) | −0.1% (3) | +9.8% (2) | −8.9% (4) | −0.7% (6) |
| M4 Pro cards | +0.7% (3) | −27.5% (6) | −13.4% (5) | −4.1% (3) | +0.5% (3) | −0.6% (6) |

**The combined path has different results.** C vs A on lists changed CPU / GPU time by +0.7% / +1.9% on M5 Max and +3.0% / −30.0% on M4 Pro. On cards the corresponding numbers were −0.1% / +0.2% and +0.9% / −28.8%. C reduced end footprint in every pair. Device GPU power increased on three of four machine-page medians. The power change reversed on M4 Pro cards. The data do not support a general CPU or power win from the taper.

* [M5 Max per-trial results](data/trials.csv) · [all six paired changes](data/changes.csv) · [summary](data/summary.csv) · [energy](data/energy.csv).
* [M4 Pro per-trial results](m4/trials.csv) · [all six paired changes](m4/changes.csv) · [summary](m4/summary.csv) · [energy](m4/energy.csv). The second computer used the same compiled Dream object and Metal library. The [kit manifest](m4/KIT.sha256) records the portable inputs. The locally linked binaries and the OS may differ.

**Noise was large.** The M5 Max had substantial CPU load. Its per-run whole-device GPU power ranged from 0.43 to 2.16 W. The M4 Pro ranged from 1.11 to 29.51 W. It reported the GPU active for 47.5% to 100% of monitored time. The meter covers every GPU client. No activity from another app is identified or removed. We kept all 72 trials. Timing by command feedback includes interference. Process energy estimates and gross GPU energy have different accounting boundaries.

The 39,144 submissions per machine included every late start. At least 96% of each process interval had full energy samples. On M5 Max, 69 starts and 164 GPU completions were later than one nominal period after the recorded due time. On M4 Pro those counts were 17 and 403. The test had to wait for a slot zero times on M5 Max and four times on M4 Pro. These are offline scheduling diagnostics. They do not count frames on a display. The actual app uses a bounded nonblocking slot check.

## Is the direct kernel cheaper under sustained work?

The [second control](LOAD.md) ran at about 4,000 passes per second, using the same queue and constant frame count. Both renderers received the original stream 16 times per block. Each of 16 pairs had the opposite order in the adjacent pair. These results use classic Metal. They cannot predict power in a window at 120 Hz.

| Direct vs map on M5 Max | Median CPU time change | Median GPU time change | Median device GPU energy per pass change |
|---|---:|---:|---:|
| List, 8 pairs | +0.7% (4 lower) | −7.5% (7 lower) | −5.3% (7 lower) |
| Cards, 8 pairs | +11.6% (2 lower) | −6.2% (7 lower) | −1.0% (5 lower) |

A meter startup attempt ended before the first timed block. The test now requires sample data before starting. The complete run rendered 557,056 images with 4,489 of 34,816 batches exceeding the deliberately short 4 ms target. Every pass is charged. [All work and idle intervals](load/trials.csv) · [paired results](load/changes.csv) · [raw GPU energy](load/energy.csv).

## Reproduce without a display link

The first commands re-evaluate archived image digests, scheduled and actual times, completions, energy coverage, byte counts and paired results. They require Python and a C compiler. The second group builds on macOS 26+ with Apple silicon, Metal tools and the pinned Dream compiler. Measurements go to new directories. Run one at a time.

```sh
python3 -B surface/tile/rank.py
python3 -B surface/tile/report.py
python3 -B surface/tile/report.py surface/tile/m4
python3 -B surface/tile/sustain.py

./build.sh
./surface/tile/check.sh
./surface/tile/application.sh
./surface/tile/load.sh
python3 -B surface/tile/search.py build/new-screen
python3 -B surface/tile/rank.py build/new-screen --write
python3 -B surface/tile/confirm.py build/new-trials --screen build/new-screen
python3 -B surface/tile/report.py build/new-trials --screen build/new-screen --write
python3 -B surface/tile/sustain.py build/new-load --measure
```

The full replay checks require the original reference hashes. The [portable kit](package.py) also supports a second Mac with a different rasterizer. Run `python3 -B surface/tile/package.py build/portable` on the build machine and copy the resulting directory to the second computer. Run `./Check.command --quick` there for 2,232 local image comparisons, `./Check.command` for every arm, or `./Check.command --time` for the full comparison with energy counters. No Xcode Metal compiler is needed on the destination. The kit contains no display-link or window launcher.

The optional app build supports the static whole-drawable split driver in `Smooth.command` with `--tile` and the `extend` or `taper` filter. A future isolated live test can compare A, B and C on one captured gesture with `--tile --filter taper --record-compare`. Read the [desktop incident](../INCIDENT.md) first. No live tests were run here.
