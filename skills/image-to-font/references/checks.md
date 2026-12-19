# The checks and what fixes each

`build` prints the warnings from `proofs/checks.json`. A warning is a reason to look, not a verdict.

| Check | Means | Look at | Usual cause and fix |
|---|---|---|---|
| `label` | The cut looks unlike others with the same label, or more like a different letter | `proofs/cuts.png` | A misread box. `unlabel` the band (it also takes those letters out of the font source) and read it again. This is the one to take most seriously |
| `cap_height` | A capital is more than 12% off the height of its line's capitals | the band picture | A lowercase read as a capital, a box that caught a neighbour, or bands at different sizes sharing a `--line` name |
| `trace_iou` | The trace covers less of the ink than it should for its size | `proofs/overlays.png` | A soft or small image. A larger source helps; otherwise report it |
| `contours` | More than four separate shapes in one letter | `proofs/overlays.png` | Specks, texture or a broken print traced as shapes. `set <project> metrics.min_contour_area 200` then rebuild drops small ones (units are font units squared) |
| `few_glyphs` | Fewer than ten letters | `status` | Little to work from. Say so |
| `width` | A letter with no width | the UFO | A failed trace; report the letter |

Notes (not warnings): `specks` marks beside a letter were left out; `pieces` a letter was joined from
more than one piece of ink (right for i and j, worth a look for others); `cap_from_ascenders` a line had
no capitals, so its size was taken from the tallest lowercase.

Things no check catches, so look for them:

- **A line proof where the new font runs much wider or tighter than the image.** Expect it a little
  tight: on a test page every line set about a tenth narrower than printed, figures most of all,
  because the rule gives round and open sides less room than the page did. Spacing is taken from
  the median gap in the image. `set <project> metrics.spacing.straight 30` sets the space beside a
  straight stem by hand (font units, 1000 to the em), then `build --stages justify,matrix,proof`.
- **Letters at different heights in the line proof.** The band's baseline was thrown by a tilted image
  or a stray mark. Straighten the image and start the page again.
- **The wrong tracer.** The build output names the tracer. `ITF_TRACER=potrace` or `glyph-tracer`
  forces one.
