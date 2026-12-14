# Videoshell

Turn a clip into a loop, spin a vector mark on a transparent background, or
render a procedural title. Each command takes local files and produces an
ordinary movie you can use in the next command. Use it from the shell; there's
no service or project database to set up.

## First run on Apple Silicon

You'll need the Xcode command line tools, Python 3.11+, FFmpeg with libx264,
ffprobe, CMake 3.21+ and OpenCV **4.11.0 with contrib/optflow**. POV-Ray 3.7
is optional for scene and title rendering. The Python code uses the standard
library. No system Python packages or shell profile edits are needed.

```sh
git clone https://github.com/kugg/videoshell.git
cd videoshell
make doctor
# Only if the matching OpenCV isn't installed, build the pinned pair locally:
# sh scripts/opencv.sh
make build
make test
make demo
```

`make doctor` reports missing helpers before the first build. See
[building from source](docs/build.md) for installing prerequisites, choosing
an existing OpenCV, strict architecture checks and isolated tests.

`make demo` prints a new `build/demo.…` path. Play **jingle.mp4** there to see
an animated alpha overlay composited over a generated test pattern. Compare
`loop.mp4` with `source.mp4`, and open `notch.mov` over a contrasting background.
Only the small, purpose-made inputs in `examples/` belong in Git.

Run the following examples from the checkout. Use new names on each run or
point `-o` to your own project directory. Put `bin/` on `PATH` to use the
commands elsewhere, e.g. `export PATH="$PWD/bin:$PATH"` in this terminal.

## Make one loop from a clip

```sh
vs=./bin/videoshell
"$vs" loop suggest 'street at night.mp4' --duration 4 --count 5
"$vs" loop auto 'street at night.mp4' --duration 4 -o street-loop.mp4
```

`suggest` decodes small grayscale frames and compares horizontal gradients,
brightness and the preceding frame near the requested duration. Lower scores
indicate closer matches. This is a ranking aid; watch a few repetitions before
choosing a seam. `auto` renders only the first choice.

For hands-on editing, request headerless `start,end` CSV, then substitute your
chosen pair in the second command:

```sh
"$vs" loop suggest input.mp4 --duration 5 --window 8 --format csv
"$vs" loop render input.mp4 --start 431 --end 531 --window 8 --method deepflow -o take.mp4
```

Indices are **zero-based, end exclusive**. This produces 100 frames. Leave at
least eight frames before the start and eight after the exclusive end here.
`--window 8` creates a 16-frame transition. The movie begins at that transition
so the file boundary joins two consecutive frames. `deepflow` warps both sides
with OpenCV, `farneback` is a faster optical-flow alternative and `blend` just
dissolves. Use constant-rate input; frame-based effects render at the average
input rate and omit audio. No JPEG stacks or motion maps are written.

## Make a jingle

```sh
bin/videoshell shader logo examples/notch.svg --size 1280x720 --fps 30 --duration 3 -o mark.mov
bin/videoshell shader render examples/relay.frag --size 1280x720 --fps 30 --duration 3 -o rings.mp4
bin/videoshell compose overlay rings.mp4 mark.mov --fps 30 -o ident.mp4
bin/videoshell shader dither ident.mp4 -o retro.mp4
```

On macOS, the logo command rasterizes SVG via `sips` or takes a transparent PNG.
It thresholds the alpha mask, computes a signed distance field once at render
resolution, then rotates and shades the extrusion. This is a raster approximation:
test thin strokes at delivery resolution. Write straight (unpremultiplied) RGBA
in shaders. `.mov` preserves alpha in ProRes 4444; `.mp4` composites over black
before encoding H.264. The dither effect uses a generated 8×8 ordered matrix.

For your own GLSL 330 core fragment shader, declare `uniform vec2 u_resolution`,
`uniform float u_time` (seconds) and `uniform float u_phase` (0 inclusive to 1
exclusive). Start with [relay.frag](examples/relay.frag). Use periodic functions
of `u_phase` for a clean seam. Rendering uses the system OpenGL framework.

`compose overlay` centers the second input at its original size. It repeats
both layers to their shortest common period, including the first background
audio track when present. Dissimilar lengths can yield a long period; specify
`--duration 6` to cut at six seconds, which may introduce a seam. Periods over
ten minutes require a shorter explicit duration.

## Procedural scenes and titles

```sh
bin/videoshell povray palette --colors '#07182F,#27CC9C,#FEA24F' -o gradient.inc
bin/videoshell povray render examples/orbit.pov --fps 24 --duration 4 -o orbit.mp4
bin/videoshell povray text 'Doors open' --duration 3 --fps 24 -o doors.mp4
```

The palette declares `CustomColorMap`; include it with `#include "gradient.inc"`
in your own scene. Each frame sets `clock` to `index / frame_count`, omitting
the duplicate end frame. Start from [orbit.pov](examples/orbit.pov). Includes
can live next to the scene. The title uses POV-Ray's `timrom.ttf` by default;
pass `--font path/to/your.ttf` to use your own TrueType file. Use trusted scene,
font, shader and media inputs: renderers execute scene instructions locally.

## PS1 and PS2 saves to editable 3D

`bin/videoshell save inspect SAVE` prints a JSON plan. `save auto` uses Blender
4.4+ to build, reopen and check a `.blend` or `.glb`. Use your own artwork or
player-created levels. A PS2 browser model is stored geometry; a PS1 icon
becomes a new relief. For object placement use `--layout` with a documented
save layout and your own OBJ files. A save alone does not include the game's
executable logic or its library of models.

```sh
python3 examples/save_demo.py build/saves
bin/videoshell save inspect build/saves/garden
bin/videoshell save auto build/saves/garden -o build/saves/crystal.glb
bin/videoshell save auto build/saves/kite.sav -o build/saves/kite.blend
bin/videoshell save auto build/saves/garden --layout build/saves/layout.json -o build/saves/level.blend
```

For a PS1 **OpenEmu quicksave**, try
`bin/videoshell save inspect --openemu "Game folder"`.
The Mednafen connector can reconstruct the visible polygons
of a supported frame as editable meshes. Depth is estimated from draw order.

See [save inputs and level mappings](docs/saves.md) for supported formats,
automatic profile selection, and a Blender → POV-Ray turntable.

## Other tools

```sh
bin/videoshell scenes input.mp4 --threshold 0.3 --format csv
bin/videoshell effect stutter input.mp4 --frames 5 --repeat 3 -o chopped.mp4
bin/videoshell encode input.mov --preset h264 -o preview.mp4
bin/videoshell encode input.mov --preset p10-pal -o sample.avi
```

Scene CSV is `seconds,score`. Stutter repeats every block including the last
partial one. `p10-pal` makes 640×480, 25 fps MJPEG with 44.1 kHz stereo PCM
when audio is present. Use a separate importer to manage a device's card.
File-level tests don't establish hardware compatibility.

## Build a legacy BrightSign HD120 game card

`brightsign hd120-game` compiles an external BrightScript engine, ticket JSON,
and round-layout JSON, renders money graphics for the legacy canvas, and makes
an SD-root ZIP. The game source, questions, logo, and background video stay in
your own project. See [the HD120 build guide](docs/brightsign-hd120.md) for the
input schema and a command example. This tool needs `rsvg-convert` in addition
to the usual FFmpeg and ffprobe installation.

## Outputs and disk use

Render to a local filesystem supporting hard links, such as APFS. Each job
stages output beside its destination and decodes the video to check it before
publication. Existing output and `.vs.json` recipe paths are refused. Each file
is published separately; if the second link fails, the verified movie remains.
The recipe records input basenames and hashes, settings, decoded properties and
the output hash. Keep it with your media: it can include a private title. Retain
external scene includes and fonts separately.

Shaders stream raw frames and handle up to 1,000,000 frames per job. POV-Ray
holds one PNG at a time. Stutter limits a block to 256 MiB. FFmpeg and ffprobe
limit decoded frames to 16,777,216 pixels. Each command has a 24-hour wall-clock
limit. Output size still depends on codec and duration. For help on
an individual tool, run e.g. `bin/videoshell loop render --help`.

See [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).
