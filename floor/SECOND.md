# Offscreen replication on the M4 Pro

The M5 Max fixed-work comparison favored the indexed path. Test how far that carries over to an M4 Pro, after the image check. This is a second GPU and OS, without a window. It says nothing about either panel’s pacing.

1. Use the [local transfer kit](../lab/README.md). Link on the second Mac. Keep the compiled Dream static library and Metal shader library identical. Record kernel build, chip, source and executable hashes, kit revision, generated header, linker and library fingerprints. Use external power and leave the display and power policies alone.
2. Check the meter separately. Keep both whole-GPU channels when available. If the fixed-work recording is unavailable, lacks the required contiguous sampling coverage or reaches serious thermal state, report the limitation. Never represent an unavailable field as zero power.
3. Repeat the original fixed-work schedule with classic Metal at 1440 × 900 for the list, then 1531 × 961 for cards. Run 12 adjacent pairs per scene, alternating orders with idle brackets. Both paths receive the same 12,800 changes per active block, 16 passes per submission, at a requested 4,000 passes/s. Compare app CPU and elapsed GPU time, gross energy per pass, whole GPU mW and time overruns. Block duration can stretch with load. Keep all pairs, the median of the paired differences and both order splits. Idle subtraction is secondary.
4. In separate processes, compare the linear and map implementations on both Metal APIs for offscreen memory at 1440 × 900. Use four orders with each path in each position once. Warm each process with 12 passes. Sample again after releasing its queue while keeping the target and content alive. This isolates a change in process charging. A queue release cannot guarantee immediate reclamation of every allocation.

From the repository use `./floor/build.sh`. From a portable copy use `./link.sh`. These commands run the rest from the project root. Each work test runs about two minutes and needs the separate energy reader.

```sh
./floor/context.sh --direct > build/direct-context.csv
build/energy --residency 4
for scene in list cards
do
    directory="build/$scene-direct"
    python3 floor/work.py "$directory" --measure fixed --scene "$scene" --direct
    python3 floor/deltas.py "$directory" linear map --save "$directory/deltas.csv"
done
```
