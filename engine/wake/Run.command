#!/bin/bash
# For the portable kit. The destination is relative to its root.
set -eu
cd "$(dirname "$0")/.."
test -f WAKE.sha256 || { echo 'Build the wake kit with ./Metal.command wake kit first.' >&2; exit 2; }
shasum -a 256 -c --quiet WAKE.sha256
case "${2-audit}" in
    audit) options=(--images-only);;
    probe) options=(--probe);;
    time) options=();;
    *) echo 'Expected audit, probe or time.' >&2;exit 2;;
esac
test "$#" -le 2 || exit 2
dest="${1-results}"
mkdir -- "$dest"
./Check.command "$dest/reference" audit
cp KIT.sha256 "$dest/reference/"
if [ "${#options[@]}" -gt 0 ];then
    exec /usr/bin/python3 -B wake/run.py "$dest/data" --reference "$dest/reference" --collect "${options[@]}"
fi
exec /usr/bin/python3 -B wake/run.py "$dest/data" --reference "$dest/reference" --collect
