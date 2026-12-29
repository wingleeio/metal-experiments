# The original scroll against Smooth

**Smooth cut the longest pause between changed images from 216.7 to 25.0 ms. The largest movement at the end fell from two physical pixels to 0.401 px.** It also increased the slowest time from the last movement input to exact rest by 48.7 ms. CPU time and gross GPU power rose. This single run fails the goal of reducing all costs with equal or better responsiveness.

## Evidence

The Mac launcher ran one complete fixed-order comparison before the [WindowServer interruption](../INCIDENT.md) in a separate experiment. Each fresh process received the same [1,129 scheduled packets](data/cards/motion.csv) on an Apple M5 Max with macOS 26.4, 1531 × 961 cards and 120 Hz requested on display 1. The original uses the default retained integer renderer in `Scroll.command`. Smooth uses indexed Metal 4 compute and extended settling. This was a scripted benchmark. Nobody recorded a physical flick for it. The [planned repeated list comparison](PLAN.md) never ran.

| Measurement | Scroll | Glide | Short | Smooth | Surface* |
|---|---:|---:|---:|---:|---:|
| Largest gap between changes, ms | 216.7 | 158.3 | 158.3 | 25.0 | 25.0 |
| Largest step near rest, px | 2.000 | 0.438 | 0.438 | 0.401 | 0.400 |
| Slowest exact stop, ms | 32.2 | 93.8 | 74.7 | 80.9 | 73.4 |
| Median first movement, ms | 28.0 | 27.1 | 28.9 | 35.1 | 27.6 |
| Direct input age P95, ms | 36.4 | 27.2 | 28.9 | 35.2 | 27.6 |
| Clean contact windows / 4 | 3 | 2 | 4 | 3 | 4 |
| Contact shortfall / 384 | 16 | 17 | 0 | 0 | 0 |
| Contact step errors | 15 | 17 | 0 | 1 | 0 |
| Positive / submitted | 787 / 830 | 992 / 1002 | 1015 / 1030 | 1080 / 1093 | 1088 / 1103 |
| App CPU time, ms | 314.6 | 346.8 | 317.3 | 335.3 | 260.5 |
| App GPU duration, ms | 115.3 | 149.5 | 52.4 | 55.7 | — |
| End footprint, MiB | 220.9 | 225.8 | 166.4 | 166.3 | 32.5 |
| Peak footprint, MiB | 220.9 | 225.8 | 166.4 | 166.3 | 160.3 |
| Process energy estimate, mJ | 762 | 820 | 743 | 795 | 675 |
| Whole GPU, mW | 1169 | 1228 | 1209 | 1278 | 1242 |
| Whole GPU, J | 15.68 | 16.47 | 16.22 | 17.16 | 16.66 |

[All results](data/cards/results.csv) · [Image changes](data/cards/images.csv) · [Individual stops](data/cards/image_tails.csv) · [Power samples and GPU traces](data/cards). All five paths reached 4/4 exact stops. Each cost includes all work during about 13.4 seconds after warmup, including failed presentations. One run per path cannot establish a repeatable power advantage. GPU power includes the whole desktop. The process estimate has a different accounting boundary. The rates cannot be added.

\* Surface uses a retained Metal image and a synchronized visible column in a Core Animation transaction. Only its edge has presentation times. The two movement measures use recorded positions for that column, without a whole-image timing check. The compositor still does GPU work. The other four paths receive whole-drawable presentation feedback.

## Why it changed

The original advances in integer pixels. Near rest, sparse two-pixel packets make visible steps. Glide adds fractional coverage. The shorter indexed response reduces GPU cost but can spend the entire movement before the next slow packet arrives. Smooth spreads small continuing momentum increments over up to 200 ms. A new touch cancels the response. The [extended study](../stop/REPORT.md) describes the distance bound, end marker and contact history. Smooth submitted 263 additional drawables compared with Scroll. GPU duration fell by 52% despite those extra submissions. End footprint fell 25%, CPU time rose 6.6%, and whole-GPU power rose 9.3%.

For every positively reported stopping position and its predecessor, [the image check](../../floor/stop_pixels.h) rendered the recorded uniform to a texture without a window. All four fractional Metal implementations agreed at all [215 offsets](data/cards/pixels-m5.csv). At integer offsets all channels exactly matched the original integer renderer. Step heights use the projection on the adjacent original integer images, and changed images are identified by pixel hashes. The original had eight changes in four stops, Smooth had 142. The times come from the original live drawable reports. This verifies the pixels the shaders produce for those offsets. It does not directly measure what the physical panel displayed.

## Review without running the renderer

From the repository root with Python 3.9 or later, run `./Review.command` on macOS or `python3 -B lab/recorded.py`. Add `--html Trace.html` to create a self-contained local frame viewer. Use `python3 -B surface/verify.py` to verify the larger set of studies. The offline review command reads saved images' numeric measurements. The full audit also checks and reconstructs the position and image tables.
