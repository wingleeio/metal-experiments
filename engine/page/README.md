# Prepare a retained page without starting a GPU queue

A static page can outlive the gesture that reads it. Creating Metal resources just to fill that page dominated setup on this fixture. [DMPagePaint.h](DMPagePaint.h) takes Dream's packed rectangles and the same Core Text coverage masks as the GPU painter and writes the final, pitched sRGB BGRA8 IOSurface once. It preserves the two wrap rows and mask overhang. The caller owns the published surface and must treat it as immutable. All font work, allocation and surface locking happen before handoff.

The producer accepts the fixed independent quads in this experiment. A budget limits the final allocation including pitch. Check both the return value and the layout before installing the page. Keep the old page if preparation fails. This routine doesn't implement general overlapping translucent content, path effects or dynamic web painting. Glyph caches, scratch and the display reader have separate costs.

## Fresh process results on the M5 Max

Eight balanced blocks per layout. The [measurements](m5/summary.csv) include preparation up to a readable surface. Percent changes are medians of [paired changes](m5/paired.csv). The image validation read and scrolling come afterwards.

| Geometry and producer | CPU ms | Elapsed ms | Process energy mJ | Peak MiB |
|---|---:|---:|---:|---:|
| G full GPU | 16.85 | 37.99 | 73.37 | 153.91 |
| C full direct fill | 6.70 | 8.71 | 28.31 | 21.78 |
| N compact GPU | 17.86 | 38.05 | 81.22 | 147.38 |
| D compact direct fill | 5.84 | 7.89 | 28.68 | 14.65 |

With the same full-width output, CPU fell 59.7%, elapsed time 76.4%, process energy 61.3% and peak footprint 85.8%. Each improved in all eight pairs. Both new producers submitted zero GPU commands during preparation. Packing four bands saved another 7.14 MiB versus C, with inconsistent process energy changes. A compact layer tree can have a different cost on every refresh. See the [final reader comparison](../composed/README.md) before choosing the layout.

## Check scrolling and recontact

The [image audit](m5/images.csv) ran 28 sequences through offscreen Core Animation on a Metal target. Every one of the 19,208 C samples was byte-identical to the corresponding archived GPU-prepared full page. The compact check took 4,843 samples each for N and D, including interrupted contact and cancellation at both scales. The compact pair matched each other exactly. Against the full page, 445 compact samples differed, all at fractional coordinates. Every integer image matched. The maximum absolute projected error across paths was 0.003509 physical px or less. The validator detected no lost or reversed step in these image comparisons. Timing is tested separately with the compositor running in real time.

## Reproduce

Follow the [Metal lab setup](../../lab/METAL.md). `./Metal.command page audit` runs the preparation pairs and a small image set. `./Metal.command page time` includes every image sequence. Both run without a window. The linked application uses the same input owner as [entry](../entry/README.md). The build checks argument parsing without starting a display session.

```sh
python3 -B engine/page/report.py
python3 -B engine/page/images.py
```

The [plan](PLAN.md) separates byte-level comparisons of the backing surface from the final offscreen images. Stored process energy cannot be interpreted as GPU power. Display-server and scanout costs remain unmeasured.
