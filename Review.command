#!/bin/sh
# Read saved measurements only. Do not open a test window or submit GPU work.
set -eu
cd "$(dirname "$0")"
exec /usr/bin/python3 -B lab/recorded.py "$@"
