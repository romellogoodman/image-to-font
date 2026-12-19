# What the survey can and cannot separate

The survey is geometry, not reading. Rows of the page that hold ink form a band; a band at least
`--min-line-height` pixels tall is a line of letters. Inside a band, columns that hold ink form a
letter, split at the blank columns between letters.

It handles by itself:

- **A letter in pieces stacked above each other** (the dot of an i, a colon, an accent): one box.
- **Letters that overhang without touching** (f over o, T over a, most italics): separate boxes that
  overlap. `cut` keeps the neighbour out of each.
- **Specks**: ignored when small beside the letter.
- **A chip beside a letter** (the worn arm of a T, a broken serif): kept in the letter's box when it
  holds less than a fifth of the letter's ink.

It cannot handle, and what to do:

| What you see on the sheet | Why | Do this |
|---|---|---|
| One box round two or more letters | Their ink touches (a ligature, tight setting, connected script) | Label the box `[fi]`. No glyph is made from it. If most of the line is like this, as in a script face, this skill cannot make that font: say so |
| One letter in two boxes side by side | The letter is drawn in separate parts of similar size (stencil, a print broken in half, an open `"`) | Label each part `~`. That letter is lost from this image, so take it from another line if one shows it |
| One band covering the whole page | A border, a dark edge from the scanner, or a photo's background joins every row | `add` again with `--crop` inside the border |
| Two lines in one band | The lines overlap in height (tight leading, a descender meeting an ascender) or the page is tilted | Crop to one line per `add`, or straighten the image first |
| Two columns read as one line | A band runs the full width | Crop to one column |
| Small print picked up as bands | `--min-line-height` too low | Raise it; or leave those bands unlabeled |
| Nothing found | Letters shorter than `--min-line-height`, or very low contrast | Lower it; check `add` enlarged the image; try `--scale` |

A photo taken at an angle gives letters that lean and lines that slope. The survey does not straighten
anything. Straighten and flatten the image before `add`, or tell the person the font will carry the slant.

Letters need height to trace well. `add` enlarges an image whose tallest line is under 200 px, but
enlarging adds no detail: a letter 30 px tall in the original gives a soft, rounded outline. Ask for a
larger image when there is one.
