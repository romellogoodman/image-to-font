# What a strike lacks, and how to finish it

The font in `dist/` works: it installs, and types the letters it has. It is still the start of a
typeface. Tell the person plainly what is not there:

- **Letters the image did not show.** `status` lists what is missing from A–Z, a–z and 0–9. There is no
  punctuation, accents or symbols unless the image had them.
- **Kerning.** None. Pairs like AV and To will look loose.
- **Considered spacing.** Sidebearings are computed from each letter's shape and the gaps in the image.
  It is a fair first pass and no more.
- **Clean outlines.** The trace follows the image, so worn print, paper texture and soft pixels are in
  the outline. Curves have more points than a drawn letter would.
- **Consistency.** Two letters from different sizes or pages can differ in weight.

The file to work on is `ufo/<name>.ufo`, an open source format every font editor reads:
[Glyphs](https://glyphsapp.com) (Mac), [FontForge](https://fontforge.org) (free),
[RoboFont](https://robofont.com), [Fontra](https://fontra.xyz) (free, in the browser). Open it, draw the
missing letters from the ones that exist, clean and space, then export from the editor.

After the person edits the UFO, `build` must not run `sort` again: it rewrites traced letters from the
trace. To recompile their edited source use `build --stages matrix,proof`. Never `--fresh`.

Inside each font is a record (`ttx -t ITFR font.otf`, or `dist/<name>-provenance.json`): the image each
letter came from, its pixel box, who read it, and the source as the maker stated it. Keep it with the
font; it is what lets anyone check the work.
