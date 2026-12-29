#!/bin/bash
# Attach the independent clock or the initialization experiment to its
# underlying portable image audit. Run in a built checkout from Metal.command.
set -eu
dest="$1"
study="$2"
case "$study" in
    lane|merge) base=consume;;
    shared) base=ring;;
    delivery|mapped) base=copy;;
    *) exit 2;;
esac
/usr/bin/python3 -B "engine/$base/package.py" "$dest"
mkdir "$dest/analysis"
if test "$base" != ring; then
    files=(engine/lane/{Run.m,DMWindow.h,PLAN.md,build.sh,collect.py,report.py,motion.py,meters.py}
           engine/contact/stalls.py floor/work.py lab/score.py scripts/analyze.py)
    if test "$base" = copy || test "$study" = merge; then
        files+=(engine/merge/{PLAN.md,prepare.py,build.sh,DMRate.h,measure.py})
    fi
    if test "$base" = copy; then
        files+=(engine/delivery/{PLAN.md,prepare.py,build.sh,run.py,report.py})
        if test "$study" = mapped;then
            files+=(engine/delivery/misses.py engine/shared/{Worker.h,DMDictionary.h}
                engine/mapped/{PLAN.md,run.py,report.py,build.sh,prepare.py,ClientMapped.h,DMMappedWrite.h,stream.patch})
        fi
    fi
else
    files=(engine/shared/{PLAN.md,DMDictionary.h,Worker.h,build.sh,prepare.py,report.py}
           engine/peak/{DMOnePaint.h,UsageTrace.h,prepare.py})
fi
for file in "${files[@]}"; do
    mkdir -p "$dest/analysis/$(dirname "$file")"
    cp "$file" "$dest/analysis/$file"
done
cp lab/worker.command "$dest/Bench.command"
echo "$study" >"$dest/Study.txt"
cd "$dest"
shopt -s nullglob
name=$(printf '%s' "$base" | tr '[:lower:]' '[:upper:]')
shasum -a 256 KIT.sha256 "$name.sha256" Bench.command Study.txt analysis/*/*.* analysis/*/*/*.* >Bench.sha256
shasum -a 256 -c --quiet Bench.sha256 KIT.sha256 "$name.sha256"
