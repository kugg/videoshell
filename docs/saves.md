# From a save to a Blender scene

Run the [example](../README.md#ps1-and-ps2-saves-to-editable-3d) in a fresh
directory under `build/`. `save inspect` needs only Python 3.11+. `save auto`
looks for Blender on `PATH` or in `/Applications/Blender.app`. Tested on 4.4.3.
No emulator, disc image, GPU capture or network service is involved. Use saves
and artwork you've created or have permission to adapt. The examples are
original generated fixtures, not a compatibility claim about any title.

## What goes in

* **PS1:** raw `SC` save in whole 8 KiB blocks, single `.mcs`, or 128 KiB
  `MC` card (`.mcr`, `.mcd`). The reader follows live block chains. When a
  card contains several saves, `inspect` returns their first block numbers.
  Rerun either command with `--slot N` (1–15). Each nonblank 16×16 icon frame
  becomes a separate colored one-pixel-deep mesh. Adjacent pixels share edges.
* **PS2:** an exported save directory with `icon.sys`, `icon.sys` itself, or a
  flat EMS `.psu` archive. Export one save first for whole `.ps2` cards.
  The view, copy and delete references select distinct browser icon files.
  The reader supports triangle lists, up to 16 poses, UVs and 128×128 16-bit
  textures (types 7 raw and 15 signed-run RLE). Extra poses become shape
  keys. Use Material Preview to see color. Lighting, normals, alpha and
  animation timing are not reproduced from the console.
* **A player-built level:** `--layout FILE.json` selects placements instead of
  icons. `--layout DIRECTORY` tries a catalog of JSON profiles, ignoring recipe
  files. It checks the platform, member and signature, accepting exactly one
  matching profile. Missing or ambiguous matches stop the job. The tool does
  not invent objects if the save or layout is unknown.

`inspect` emits the selected adapter, planned objects, transforms and triangle
counts. `auto` runs the same plan in background Blender, reopens its own
output and checks object names, triangle counts, positions and expected mesh
attributes. The `.vs.json` recipe contains input basenames and SHA-256 hashes,
the plan and Blender version. No existing file or recipe is replaced.

## OpenEmu PS1 snapshots

Make a quicksave in OpenEmu during gameplay. Use the exact game folder name
under `~/Library/Application Support/OpenEmu/Save States/PlayStation/`:

```sh
bin/videoshell save inspect --openemu 'Game folder'
bin/videoshell save auto --openemu 'Game folder' -o build/view.blend
```

`--openemu` selects `Quick Save State.oesavestate` in that folder. You can
also pass an explicit `.oesavestate` directory as the source, e.g. for a
named snapshot, custom library or translated filename. Only `State` is read;
the game need not be running. Use an output outside the bundle.

The connector supports little-endian Mednafen `MDFNSVST` states (raw or
gzip, 16 MiB limit before and after decompression). It matches the displayed
buffer to a PS1 DrawEnv and follows a reverse ordering table in saved RAM.
It handles individual GP0 triangle and quad packets. A game using different
packet layouts or a frame taken while the table was cleared may yield no
usable list. Try saving again from another shot.

`PS1_view_25_60`, for example, identifies a group drawn from buckets 25–60.
To isolate that group, repeat the export with `--buckets 25 60`. The range
is inclusive and specific to the frame. Add `--in-frame` to discard whole
connected pieces that extend outside the screen (useful for separating
foreground objects from the road). Groups reflect gaps in draw order,
not named game objects. Smaller numbers typically mean closer surfaces.
Vertices are projected from the origin looking along +Y with Z up and a
4:3 aspect. Their estimated depths and scene scale are approximate. Vertex
tints are preserved; texture pages, unseen faces, rigs and gameplay logic
are not reconstructed. The Blender view initially faces the captured frame.

For a memory-card save inside a snapshot, use `--card 1` (ports 1–8) and
`--slot` as needed. This selects the PS1 icon or placement workflow instead.
Without `--card`, an explicit `--layout` addresses the saved 2 MiB main RAM
from offset zero instead of the SC block. Neither option uses the draw list.

References: [OpenEmu save bundles](https://github.com/OpenEmu/OpenEmu/blob/master/OpenEmu/OEDBSaveState.swift),
[Mednafen state serialization](https://github.com/OpenEmu/Mednafen-Core/blob/master/mednafen/state.cpp)
and [PSX-SPX GPU packets](https://psx-spx.consoledev.net/graphicsprocessingunitgpu/).

## Binding a documented placement table

The demo `garden/level.dat` references three instances of the supplied
`pavilion.obj`. Changing a position or heading in the save changes the
corresponding editable object. The full form of the demo's layout is:

```json
{
  "member": "level.dat", "offset": 0, "magic": "PLOT",
  "count_at": 4, "start": 6, "stride": 10, "units": 100,
  "fields": {"id": 0, "x": 2, "y": 4, "z": 6, "yaw": 8},
  "models": {"1": "pavilion.obj"}
}
```

* Omit `member` on PS1. Offsets are in bytes from the start of the PS2
  member or PS1 `SC` block, after assembling any chained blocks. `offset`
  defaults to 0; `magic` is a 1–32 character printable ASCII signature.
* `count_at` defaults to the byte after the signature. The unsigned 16-bit
  count is followed by records unless `start` supplies their absolute offset.
  `stride` and `fields` default to the example. Field offsets are relative to
  each record. All fields are little-endian 16-bit values: unsigned type ID,
  signed Blender XYZ (Z up) divided by `units` (default 1), and optional
  unsigned yaw around Z (65536 per turn). Inspection reports radians.
* Put geometry-only UTF-8 OBJs next to the profile. Use `v x y z` and `f`
  with positive indices of already defined vertices, triangles or quads.
  Materials, normals and UV references are ignored. Each ID must be mapped.
  Formats with other encodings or rules need their own adapter.

## Optional low-resolution turntable

For a trusted mesh-only `.blend` from the demo, use Blender's installed
**POV@Ble** extension (tested with `bl_ext.blender_org.povable` 0.1.8).
This separate step uses the add-on's `render.write_pov` and appends a camera
orbit driven by POV-Ray `clock`. It stages a flat-color preview with hard
shadows and a checker floor. Edit the `.blend` geometry or the exported `.pov`
between steps. The preview replaces materials in memory only.

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --disable-autoexec --offline-mode \
  build/saves/level.blend --python-exit-code 1 --python examples/povable_turntable.py -- build/saves/level.pov
bin/videoshell povray render build/saves/level.pov --size 320x240 --fps 12 --duration 4 -o build/saves/orbit.mp4
```

## Limits

Use regular local files, no links. Referenced filenames must be plain ASCII
basenames without separators. A save input can be at most 16 MiB, a profile
64 KiB, an OBJ 2 MiB, all reads combined 32 MiB. Maximum 512 placements,
64 bindings, 200,000 vertices plus twice the face count across placed models.
Blender has 120 seconds to export and check the result.

Format references: [PSX-SPX memory cards](https://psx-spx.consoledev.net/controllersandmemorycards/#memory-card-data-format),
[PS2 Save Tools: icon.sys](https://www.ps2savetools.com/documents/iconsys-format/),
[EMS archive](https://www.ps2savetools.com/documents/ps2-save-game-format-for-ems-adapter-psu/)
and [Martin Åkesson's PS2 Icon Format](https://www.ps2savetools.com/ps2icon-0.5.pdf).
