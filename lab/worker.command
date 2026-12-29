#!/bin/bash
# Offscreen Metal only. Can be run in a portable copy of a verified kit.
set -eu
cd "$(dirname "$0")"
umask 077
export PYTHONDONTWRITEBYTECODE=1
mode="${1-audit}"
case "$mode" in audit|time) ;; *) echo 'Use ./Bench.command audit or ./Bench.command time' >&2;exit 2;; esac
test "$#" -le 1 && test "$(uname -s)-$(uname -m)" = Darwin-arm64
shasum -a 256 -c --quiet Bench.sha256
study=$(cat Study.txt)
case "$study" in lane|merge) base=consume;;shared) base=ring;;delivery|mapped) base=copy;;*) exit 2;;esac
results=$(mktemp -d "results-$study.XXXXXXXX")
echo "Running offscreen Metal $study $mode. Results go to $results"
if test "$study" = mapped; then
    echo "M and D use GPU writes. C copies the full viewport. R lends a read-only view."
    echo "Output is a local Metal texture. Time mode takes about 15 minutes."
elif test "$study" = delivery; then
    echo "F and M sample a full page. K and D use a dictionary. M and D group close packets."
    if test "$mode" = time; then
        echo "Allow about 14 minutes. Keep power settings and other GPU activity stable."
    fi
fi
"$base/Run.command" "$results/reference" audit
name=$(printf '%s' "$base" | tr '[:lower:]' '[:upper:]')
cp KIT.sha256 "$name.sha256" "$results/reference/"
if test "$base" = copy; then
    args=(. "$results/data" --reference "$results/reference")
    if test "$mode" = audit; then args+=(--audit-only);fi
    /usr/bin/python3 -B "analysis/engine/$study"/run.py "${args[@]}"
    if test "$mode" = time;then
        /usr/bin/python3 -B "analysis/engine/$study"/report.py "$results/data" --reference "$results/reference" --write
    fi
elif test "$study" = merge; then
    args=(--collect . --reference "$results/reference" "$results/data")
    if test "$mode" = audit; then args+=(--audit-only);fi
    /usr/bin/python3 -B analysis/engine/merge/measure.py "${args[@]}"
elif test "$study" = lane; then
    args=(. "$results/data" --reference "$results/reference")
    if test "$mode" = audit; then args+=(--audit-only);fi
    /usr/bin/python3 -B analysis/engine/lane/collect.py "${args[@]}"
    if test "$mode" = time;then
        /usr/bin/python3 -B analysis/engine/lane/report.py "$results/data" --reference "$results/reference" --write
    fi
elif test "$mode" = time; then
    /usr/bin/python3 -B analysis/engine/shared/report.py --collect . --reference "$results/reference" "$results/data"
else
    analysis/engine/shared/build.sh .
    for k in D L S T;do
        WORKER="$k" MTL_DEBUG_LAYER=1 build/shared/run R 0 sweep <ring/normal.tape
        WORKER="$k" MTL_DEBUG_LAYER=1 build/shared/run R 0 audit <ring/normal.tape >"$results/$k.csv"
        cmp "$results/reference/R.csv" "$results/$k.csv"
        echo "$k verified"
    done
fi
echo "Checked $results. No window or screen presentation measured."
