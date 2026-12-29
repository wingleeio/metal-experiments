#!/bin/bash
# No test windows, live input, display link or screen capture.
set -eu
cd "$(dirname "$0")"
case "${1-}" in
    replay)
        test "$#" -eq 1 || { echo "Replay takes no extra arguments." >&2; exit 2; }
        echo "Rechecking the recorded texture deadlines and device counters. No GPU test."
        python3 -B lab/playout/report.py
        exec python3 -B lab/residency/report.py
        ;;
    --help|-h)
        echo 'Usage: ./Metal.command [direct|slots|dispatch|component|views|columns|candidate|batch|lean|wake] [audit|probe|time|kit]'
        echo 'Use ./Metal.command replay to verify saved motion and power without building or using a GPU.'
        echo 'The default checks all images on the GPU. Probe adds one stress block.'
        echo 'Time adds eight ordinary and four stress blocks. Kit only builds a portable folder.'
        echo 'Wake uses one block for probe and twelve blocks for time. No presentation tests.'
        exit 0;;
esac
study="${1-direct}"
mode="${2-audit}"
case "$study" in direct|slots|dispatch|component|views|columns|candidate|batch|lean|wake) ;; *) echo "Expected direct, slots, dispatch, component, views, columns, candidate, batch, lean or wake." >&2;exit 2;;esac
case "$mode" in audit|probe|time|kit) ;; *) echo 'Expected audit, probe, time or kit.' >&2;exit 2;;esac
test "$#" -le 2 || exit 2
test "$(uname -s)-$(uname -m)" = Darwin-arm64 || { echo 'Use an Apple silicon Mac for Metal tests.' >&2;exit 2; }
if test -z "${DREAM-}" && test -n "${DREAM_REPO-}"; then
    export DREAM="$DREAM_REPO/target/fastrel/dream"
fi
export DREAM="${DREAM:-../dream/target/fastrel/dream}"
test -x "$DREAM" || { echo 'Set DREAM to the pinned compiler from README.md first.' >&2;exit 2; }
test "${MTL_DEBUG_LAYER-0}" = 0 || { echo 'Unset MTL_DEBUG_LAYER before collecting data.' >&2;exit 2; }
export PYTHONDONTWRITEBYTECODE=1
umask 077
mkdir -p build
work=$(mktemp -d "build/metal-$study.XXXXXXXX")
kit="$work/kit"
echo "Offscreen $study   $work"
./surface/tile/build.sh
./surface/arrival/direct/build.sh
src="surface/arrival/$study"
case "$study" in component|views|columns|candidate|batch|lean|wake) src=engine;; esac
if test "$study" != direct; then "$src/build.sh"; fi
case "$study" in views|columns|candidate|batch|lean) src="engine/$study";; esac
/usr/bin/python3 -B "$src/package.py" "$kit"
if test "$study" = views || test "$study" = columns || test "$study" = candidate || test "$study" = batch || test "$study" = lean; then
    if test "$mode" = kit; then
        echo "Copy the whole $kit directory to the other Mac. Inside the kit run ./$study/Run.command results time"
        echo "Return the results folder, KIT.sha256 and the $study manifest to the build machine."
        exit 0
    fi
    "$kit/$study/Run.command" results "$mode"
    name=$(printf '%s' "$study" | tr '[:lower:]' '[:upper:]')
    cp "$kit/KIT.sha256" "$kit/$name.sha256" "$kit/results/"
    /usr/bin/python3 -B "$src/report.py" "$kit/results" --write
    /usr/bin/python3 -B "$src/report.py" "$kit/results"
    if test "$mode" = time; then /usr/bin/python3 -B lab/metal.py "$kit/results" "$study"; fi
    echo "Verified offscreen texture results in $kit/results."
    exit 0
fi
if test "$study" = wake; then
    mkdir "$kit/wake"
    cp engine/wake/{DMWake.h,DMWake.m,resume.m,check.m,collect.sh,run.py,report.py,Run.command} "$kit/wake/"
    (cd "$kit" && shasum -a 256 KIT.sha256 wake/* >WAKE.sha256)
    if test "$mode" = kit; then
        echo "Copy the whole $kit directory to the other Mac, then run ./wake/Run.command results time from the kit."
        exit 0
    fi
    "$kit/wake/Run.command" results "$mode"
    /usr/bin/python3 -B engine/report.py "$kit/results/reference" --write
    /usr/bin/python3 -B engine/wake/run.py "$kit/results/data" --reference "$kit/results/reference"
    echo "Verified texture wakeup results in $kit/results. Screen presentation is unmeasured."
    exit 0
fi
if test "$mode" = kit; then
    echo "Copy the whole $kit directory to the Mac you want to test."
    echo "Run ./Check.command results time inside that directory."
    exit 0
fi
"$kit/Check.command" results "$mode"
cp "$kit/KIT.sha256" "$kit/results/"
/usr/bin/python3 -B "$src/report.py" "$kit/results" --write
/usr/bin/python3 -B "$src/report.py" "$kit/results"
if test "$mode" = time; then
    /usr/bin/python3 -B lab/metal.py "$kit/results" "$study"
fi
echo "Results saved in $kit/results"
echo "These checks end at the local texture. Screen presentation is unmeasured."
