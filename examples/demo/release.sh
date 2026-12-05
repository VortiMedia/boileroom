#!/bin/sh
# The demo's release: copy the files of the app's main branch into live/, next to this script.
# It stands where your own deploy goes.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$here/live"
git -C "$here/app" archive main | tar -x -C "$here/live"
git -C "$here/app" rev-parse main > "$here/live/RELEASE"
