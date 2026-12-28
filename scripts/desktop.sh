#!/bin/sh
# A short desktop sample without a lab window. No user window content is read.
set -eu
date -u
pid=$(pgrep -x WindowServer)
case "$pid" in ''|*[!0-9]*) echo "WindowServer unavailable"; exit 1 ;; esac
top -l 4 -s 5 -pid "$pid" -stats command,cpu | awk '
/CPU usage/ { x=$0 }
/^WindowServer/ {
    if (i++>0){print x; printf "WindowServer %.2f%% of one core\n", $2}
}
END {if(i!=4)exit 1}'
date -u
