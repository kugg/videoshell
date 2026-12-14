#!/bin/sh
set +x
umask 077
set -eu
root=$(CDPATH= cd -P "$(dirname "$0")/.." && pwd)
if [ "$(uname -s)" = Darwin ]; then PATH="/opt/homebrew/bin:$PATH"; export PATH; fi
vs="$root/bin/videoshell"
out=$(mktemp -d "$root/build/demo.XXXXXXXX")
printf 'Demo directory: %s\n' "$out"
ffmpeg -v error -n -nostdin -f lavfi -i 'testsrc2=size=320x180:rate=24:duration=3' \
    -c:v libx264 -pix_fmt yuv420p "$out/source.mp4"
"$vs" loop suggest "$out/source.mp4" --count 3 --duration 1
"$vs" loop auto "$out/source.mp4" --duration 1 -o "$out/loop.mp4"
"$vs" povray palette --colors '#091B32,#46D7B3,#FA993E' -o "$out/teal.inc"
if [ "$(uname -s)" = Darwin ]; then
    "$vs" shader render "$root/examples/relay.frag" --size 320x180 --fps 24 --duration 2 -o "$out/relay.mov"
    "$vs" shader logo "$root/examples/notch.svg" --size 320x180 --fps 24 --duration 2 -o "$out/notch.mov"
    "$vs" compose overlay "$out/source.mp4" "$out/relay.mov" --fps 24 -o "$out/jingle.mp4"
fi
if command -v povray >/dev/null 2>&1; then
    "$vs" povray render "$root/examples/orbit.pov" --size 320x180 --fps 12 --duration 1 -o "$out/orbit.mp4"
fi
