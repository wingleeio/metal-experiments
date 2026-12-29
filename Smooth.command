#!/bin/sh
set -eu
cd "$(dirname "$0")"
# The ordinary entry point is safe for a work desktop. A presentation
# service restart during testing is recorded in surface/INCIDENT.md.
case "${1-}" in
    --live)
        shift
        echo "Experimental presentation path. A WindowServer crash occurred during testing. Use only an isolated test session." >&2
        if [ "${1-}" = "--relay" ]; then
            shift
            variant=demo
            if [ "${1-}" = "--guarded" ] || [ "${1-}" = "--bounded" ] || [ "${1-}" = "--cadence" ] || [ "${1-}" = "--page" ]; then
                variant="${1#--}"
                shift
                set -- --on-input "$@"
            fi
            if [ ! -x "build/relay/$variant" ] || [ ! -f build/relay/scroll.metallib ]; then
                echo "The handoff comparison needs a source checkout. Build with ./surface/tile/build.sh then ./surface/relay/application.sh for the original comparison. Use ./engine/entry/application.sh for --cadence or ./engine/page/build.sh for --page." >&2
                exit 2
            fi
            exec "build/relay/$variant" --live "$@"
        fi
        exec /usr/bin/python3 -B lab/manual.py --smooth "$@"
        ;;
    --help|-h)
        echo "Default: review the M5 Max traces offline. Use --html FILE for an offline frame viewer."
        echo "Live tests are experimental. A WindowServer crash occurred during testing."
        echo "The source checkout adds --live --relay [--on-input] [--compact-page] [--manual] [--screen N] [--list] for 120 Hz."
        echo "Put --guarded immediately after --relay for the revised on-input timing on full-width cards."
        echo "Use --bounded in that position for the shorter 120 Hz ending with the same guarded input."
        echo "Use --cadence there for the tested dense-momentum rule and bounded ending."
        echo "Use --page there for the same cadence rule with direct immutable surface preparation."
        echo "The --on-input option can install known movement before the next callback."
        echo "The --compact-page option uses the 10.89 MiB cache on the tested cards. Other layouts use the full page."
        echo "Space switches manual and automatic movement. Esc closes the relay window."
        echo "Options for an isolated lab session with --live follow."
        exec /usr/bin/python3 -B lab/manual.py --smooth --help
        ;;
    ""|--html)
        exec ./Review.command "$@"
        ;;
    *)
        echo "Live rendering disabled by default after a WindowServer crash. Use ./Review.command or read ./Smooth.command --help." >&2
        exit 2
        ;;
esac
