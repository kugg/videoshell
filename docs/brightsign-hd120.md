# Building an HD120 game card

This command turns **external game files** into an SD-root ZIP. Videoshell does
not include the game's BrightScript engine, questions, layout pool, logo, or
background movie, and the command does not write to an SD card.

```sh
bin/videoshell brightsign hd120-game \
  --engine /path/to/autorun.brs \
  --content /path/to/content-all35.json \
  --plans /path/to/deck-plans.json \
  --logo /path/to/logo.png \
  --background /path/to/cityscape.mp4 \
  -o /path/to/new-hd120-sd-root.zip
```

The engine can be a bare template or an existing `autorun.brs`. If it contains
`' BEGIN GENERATED DATA`, the compiler replaces the block from that marker to
the end. The engine must call `BuildPacks()` and `BuildPlans()`. The compiler
emits those functions using the supplied JSON. It transliterates ticket text
to ASCII for the older BrightScript graphics path and doubles embedded quotes.
It requires contiguous ticket IDs starting at 1. Each layout must contain
four round arrays and use every ticket ID exactly once; all layouts must have
the same round sizes. Power questions must use the engine's ×2 rule.

The ticket format is `{"tickets":[...]}`. Every ticket needs `id`, `title`,
`question`, and `yes`/`no` objects with integer
`company_value_delta_millions` and text `outcome`. Optional
`delayed_consequence` objects have those same two fields. `source_id`,
`power_question`, and `power_multiplier` are optional. The plans file is
`{"layouts":[[[round1 ids],[round2 ids],[round3 ids],[final ids]],...]}`.
**Plan creation and balancing are game-specific**; provide a validated layout
file from the game project.

The transparent logo must be PNG. The background must be an H.264 MP4 that the
HD120 can decode; test playback on the actual player. Videoshell requires
`rsvg-convert` to rasterize the money panels, amounts, and glyphs into PNGs.
The archive contains `autorun.brs`, `logo.png`, `cityscape.mp4`, and `fx/*.png`
at its root. Extract the archive to a separate test card before changing a
working production card.

The builder validates ticket IDs and layouts, checks that every required
raster graphic was produced, reads the generated ZIP back for CRC errors, and
refuses an existing output path. These checks do not replace a real HD120
boot and controller test. The tool was checked by rebuilding the existing
NEXT, NEXT, EXIT! source outside this repository: all 158 SD-root files,
including `autorun.brs` and 155 effect PNGs, matched the existing HD120
package byte for byte.
