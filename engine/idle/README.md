# Can we release the render queue between gestures?

**Keep it for a visible page that must respond immediately.** Across 24 local deadlines per Mac the hot renderer missed none. Giving back the queue cut the packed page process from 134 to 17 MiB on M4 Pro and from 201 to 21 MiB on M5 Max. On M4 Pro even replacing the renderer **before** going idle left the first draw taking up to 42.67 ms. Most of the delay happened after the app began submitting that first image.

The first letter selects the [full-width A or packed P](../README.md) page. H keeps the working renderer, E disposes of it and immediately constructs its replacement, C constructs a replacement on the first request. Both E and C release the old queue when it has finished. The page, destination texture, device and loaded shader library survive every transition. The test does no drawing during the one-second pause.

| Page and mode | Warm MiB | Idle MiB | Median first ms | Worst first ms | Worst second ms | Misses / 12 |
|---|---:|---:|---:|---:|---:|---:|
| M4 Pro · AH | 148.45 | 148.45 | 1.436 | 1.596 | 1.498 | 0 |
| M4 Pro · AE | 148.44 | 31.56 | 15.576 | 42.674 | 43.820 | 6 |
| M4 Pro · AC | 148.45 | 31.53 | 5.240 | 16.359 | 8.529 | 3 |
| M4 Pro · PH | 134.00 | 134.00 | 1.095 | 1.542 | 1.111 | 0 |
| M4 Pro · PE | 134.00 | 16.99 | 3.657 | 15.018 | 7.305 | 2 |
| M4 Pro · PC | 133.99 | 16.95 | 9.882 | 16.235 | 8.478 | 4 |
| M5 Max · AH | 215.55 | 215.58 | 0.707 | 0.734 | 0.766 | 0 |
| M5 Max · AE | 215.50 | 35.06 | 5.863 | 6.340 | 0.980 | 0 |
| M5 Max · AC | 215.57 | 35.07 | 6.356 | 7.248 | 0.658 | 0 |
| M5 Max · PH | 201.16 | 201.18 | 0.587 | 0.721 | 0.695 | 0 |
| M5 Max · PE | 201.09 | 20.78 | 6.067 | 6.745 | 1.607 | 0 |
| M5 Max · PC | 201.11 | 20.70 | 6.451 | 7.938 | 0.693 | 0 |

Each row contains six independent launches, with two deadlines each. Warm and idle are median physical footprint. The first request includes any synchronous reconstruction. For the second, the original due date is exactly 1/120 s after the first request, even if the first request was late. This diagnostic drains each command before reusing the destination. The second duration therefore also counts any delay caused by waiting for the first. It measures completion at the GPU timestamp. There is no window, display feedback, pipeline cache purge or first-touch input acquisition here. Six samples cannot establish a P99. Compare the [M4 Pro](m4/raw.csv) and [M5 Max](m5/raw.csv) requests with the [plan](PLAN.md).

## Reproduce

Check the archived data with `python3 -B engine/idle/run.py` from the repository root. To collect new data, build the component kit and run its image audit first. The following example uses paths relative to a full checkout with [the build prerequisites](../../lab/METAL.md).

```sh
./build.sh
./surface/tile/build.sh
./surface/arrival/direct/build.sh
./engine/build.sh
python3 -B engine/package.py build/IdleKit
cd build/IdleKit
./Check.command measure audit
cp KIT.sha256 measure/
python3 -B ../../engine/idle/run.py idle --collect
python3 -B ../../engine/idle/run.py idle
```

The [runner](run.py) checks source identities, all launch orders, time ordering, the minimum pause, and the final image digest against the validated component result from the same machine. Use a fresh directory for each collection.
