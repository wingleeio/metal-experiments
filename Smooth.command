#!/bin/sh
set -eu
cd "$(dirname "$0")"
# The ordinary entry point is safe for a work desktop. A presentation
# service restart during testing is recorded in surface/INCIDENT.md.
case "${1-}" in
    --live)
        shift
        echo "Experimental presentation path. A WindowServer crash occurred during testing. Use only an isolated test session." >&2
        exec /usr/bin/python3 -B lab/manual.py --smooth "$@"
        ;;
    --help|-h)
        echo "Default: review the M5 Max traces offline. Use --html FILE for an offline frame viewer."
        echo "Live tests are experimental. A WindowServer crash occurred during testing."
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
