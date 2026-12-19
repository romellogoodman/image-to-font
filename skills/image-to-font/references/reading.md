# Reading a band

Open the band's picture (`specimens/page0001_band2.png`). Each box has a number under it, 1 to n, left
to right. Write one token per box, in order.

| Token | Means | What happens |
|---|---|---|
| `A` `g` `7` `&` `é` | That character | A glyph is made |
| `[fi]` | Several letters touching in one box | Counted, no glyph |
| `?` | A letter you cannot read with confidence | Counted, no glyph |
| `~` | Not a letter: an ornament, a rule, a blot, half of a broken letter | Counted, no glyph |
| space | A gap between words | No box; spacing uses it to skip word gaps |
| `\?` `\~` `\[` `\]` `\\` | That character itself, when the image really shows one | A glyph is made |

`--text "Pre[ci]ous ~ 82"` is ten boxes: P r e [ci] o u s ~ 8 2.

Rules that keep labels true:

- Count the boxes in the picture before you write. The command refuses a wrong count; do not pad with
  `~` to make it fit. Find the box you misread.
- Read each box as a shape, not the word as a word. Display type misleads: I and l and 1, O and 0, a
  swash capital, a long s (ſ) that looks like f. If the image is a specimen, its words may be odd on
  purpose.
- Capital or lowercase matters and decides how the letter is sized: a line's scale comes from its
  capitals. Small capitals set beside full capitals would throw that scale; label them `~`.
- An unusual character is given as itself (`ß`, `é`, `ſ`). Common ones get their usual glyph name
  (`_NAMES` in `scripts/foundry/cut.py`); any other is named by its code point, such as `uni0152`.
- Two letters drawn as one on purpose (`Æ`, `œ`) are one character. Two letters that merely touch
  (`AV` set tight) are `[AV]`.
- Largest lettering first. The first reading of a letter is the font's letter; a second `E` from a
  smaller line becomes `E.small`, an alternate with no keystroke.
- `--line` is a name for one size of lettering (`main`, `small`, `72pt`). Two bands share it only when
  they were set at the same size, such as a line of capitals over a line of lowercase. Letters on one
  line name share one scale, taken from its capitals.
- `--by human` when the person read the line to you. The default, `agent`, records that you did; pass
  your own name instead (`--by codex`) if you like.
