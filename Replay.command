#!/bin/sh
# Opt-in recording of scroll packets inside the test window only.
set -eu
cd "$(dirname "$0")"
exec ./Glide.command --record-compare "$@"
