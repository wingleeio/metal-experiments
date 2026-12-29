#!/bin/sh
# Read-only copy of the evidence and Python analysis. No application or GPU binaries.
set -eu
cd "$(dirname "$0")/.."
out="${1:-build/Review}"
if test -e "$out"; then echo "Choose a new output directory." >&2; exit 2; fi
umask 077
mkdir -p "$out/lab/fixtures" "$out/scripts" "$out/surface/baseline/data/cards"
cp Review.command "$out/"
cp lab/recordings.py lab/recorded.py lab/evidence.py lab/continuous.py lab/finish.py lab/fixture.py lab/wake.py lab/score.py lab/gesture.py lab/paired_replay.py lab/view.py lab/trace.html "$out/lab/"
cp scripts/analyze.py "$out/scripts/"
cp lab/fixtures/continuous.csv "$out/lab/fixtures/"
cp surface/baseline/data/cards/* "$out/surface/baseline/data/cards/"
mkdir -p "$out/engine/finish/data" "$out/engine/finish/shifted"
mkdir -p "$out/lab/residency" "$out/lab/playout" "$out/engine/five/data" "$out/engine/finish/handoff"
cp lab/residency/summary.csv "$out/lab/residency/"
cp lab/playout/summary.csv "$out/lab/playout/"
cp engine/five/data/stops.csv engine/five/data/comparison.csv "$out/engine/five/data/"
cp engine/finish/handoff/endpoints.csv "$out/engine/finish/handoff/"
cp engine/finish/data/stops.csv "$out/engine/finish/data/"
cp engine/finish/shifted/summary.csv "$out/engine/finish/shifted/"
for study in page shared lane merge contact composed;do
    mkdir -p "$out/engine/$study/m5"
    data=summary.csv
    if test "$study" = contact;then data=contact.csv;fi
    cp "engine/$study/m5/$data" "$out/engine/$study/m5/"
done
for study in lane merge;do
    cp "engine/$study/m5/motion.csv" "$out/engine/$study/m5/"
done
cp engine/composed/m5/paired.csv "$out/engine/composed/m5/"
for study in delivery mapped;do
    devices=$(python3 -B lab/recordings.py "$study")
    if test "$study" = delivery && test -d engine/delivery/m5-repeat; then devices="$devices m5-repeat";fi
    for device in $devices;do
        dest="$out/engine/$study/$device"
        mkdir -p "$dest"
        for file in summary.csv motion.csv verdicts.csv meters.csv;do
            cp "engine/$study/$device/$file" "$dest/"
        done
    done
done
for device in m5 m4; do
    for study in views columns candidate batch lean entry edges ring consume contact copy; do
        case " $(python3 -B lab/recordings.py "$study") " in *" $device "*) ;; *) continue ;; esac
        dest="$out/engine/$study/$device"
        mkdir -p "$dest"
        cp "engine/$study/$device/trials.csv" "engine/$study/$device/summary.csv" "$dest/"
    done
    dest="$out/surface/replica/$device"
    mkdir -p "$dest"
    cp "surface/replica/$device/trials.csv" "surface/replica/$device/environment.json" "$dest/"
    dest="$out/surface/relay/paired/$device"
    mkdir -p "$dest"
    cp "surface/relay/paired/$device/trials.csv" "surface/relay/paired/$device/environment.json" "$dest/"
    dest="$out/surface/arrival/cost/$device"
    mkdir -p "$dest"
    cp "surface/arrival/cost/$device/trials.csv" "surface/arrival/cost/$device/environment.json" "$dest/"
    mkdir -p "$out/engine/$device"
    cp "engine/$device/trials.csv" "engine/$device/summary.csv" "$out/engine/$device/"
    for study in direct slots dispatch; do
        dest="$out/surface/arrival/$study/$device"
        mkdir -p "$dest"
        cp "surface/arrival/$study/$device/trials.csv" "surface/arrival/$study/$device/summary.csv" "$dest/"
    done
    mkdir -p "$out/engine/wake/$device"
    cp "engine/wake/$device/processes.csv" "engine/wake/$device/samples.csv" "$out/engine/wake/$device/"
    mkdir -p "$out/surface/arrival/continuous/$device"
    cp "surface/arrival/continuous/$device/"{trials,ends,decision}.csv "$out/surface/arrival/continuous/$device/"
    for area in guarded/$device power/$device narrow/cost-$device; do
        mkdir -p "$out/surface/arrival/$area"
    done
    cp "surface/arrival/guarded/$device/summary.csv" "surface/arrival/guarded/$device/totals.csv" "$out/surface/arrival/guarded/$device/"
    cp "surface/arrival/power/$device/summary.csv" "surface/arrival/power/$device/totals.csv" "$out/surface/arrival/power/$device/"
    cp "surface/arrival/narrow/cost-$device/trials.csv" "$out/surface/arrival/narrow/cost-$device/"
done
for area in phase/boundary admission/images admission/data; do
    mkdir -p "$out/surface/arrival/$area"
done
cp surface/arrival/phase/boundary/*-summary.csv "$out/surface/arrival/phase/boundary/"
cp surface/arrival/admission/images/endpoints.csv surface/arrival/admission/images/jumps.csv "$out/surface/arrival/admission/images/"
cp surface/arrival/admission/data/trials.csv "$out/surface/arrival/admission/data/"
mkdir -p "$out/surface/arrival/data"
cp surface/arrival/data/endpoints.csv "$out/surface/arrival/data/"
mkdir -p "$out/surface/relay/paired/stalls"
cp surface/relay/paired/stalls/blocked.csv "$out/surface/relay/paired/stalls/"
cp lab/REVIEW.md "$out/README.md"
git rev-parse HEAD >"$out/REVISION"
(
    cd "$out"
    shasum -a 256 REVISION README.md Review.command lab/*.py lab/*.html lab/fixtures/*.csv lab/playout/*.csv lab/residency/*.csv scripts/*.py surface/baseline/data/cards/* surface/replica/*/* surface/relay/paired/*/* surface/arrival/cost/*/* surface/arrival/data/endpoints.csv \
        surface/arrival/continuous/*/*.csv surface/arrival/guarded/*/*.csv surface/arrival/power/*/*.csv surface/arrival/narrow/*/*.csv surface/arrival/phase/boundary/*.csv \
        engine/*/*.csv engine/*/*/*.csv surface/arrival/direct/*/*.csv surface/arrival/slots/*/*.csv surface/arrival/dispatch/*/*.csv \
        surface/arrival/admission/*/*.csv > REVIEW.sha256
    ./Review.command
)
