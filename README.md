# Image to Font

A Claude Code plugin that turns an image of letters into a font. Give it a scanned page, a photo of a
sign, a screenshot or your own drawing. It finds each letter, traces its edge, and gives back:

- a font (OTF and TTF) with the letters the image shows,
- a UFO, the editable source you open in a font editor to finish it,
- proofs that lay every trace over the image it came from.

What comes out is a strike, not a finished typeface: only the letters in the image, spaced by machine,
with no kerning. The name is from type founding, where a strike was the raw impression of a punch before
anyone made it into a working matrix.

The model reads which letter is in which box. It never draws a letter: every outline is traced from the
image, by [glyph-tracer](https://github.com/romellogoodman/glyph-tracer) when it is installed and by
potrace otherwise. Where the image came from is recorded in the font as the maker stated it.

## Install

You need [uv](https://docs.astral.sh/uv/) and potrace (`brew install potrace`). Then in Claude Code:

```
/plugin marketplace add romellogoodman/image-to-font
/plugin install image-to-font@image-to-font
```

and ask: "make a font from this image", with the image attached or its path.

## By hand

The skill drives one script, which works without Claude too:

```sh
I=skills/image-to-font/scripts/itf.py
uv run $I add myfont page.png --source "where it's from" --date 1907
uv run $I survey myfont                      # writes numbered pictures of each line
uv run $I label myfont --band 2 --text "Hamburg fonts" --line main
uv run $I build myfont                       # fonts in myfont/dist, proofs in myfont/proofs
```

## Where it comes from

The tracing stages were lifted out of [Phantom Foundry](https://github.com/romellogoodman/phantom-foundry),
which uses them to revive public domain type from scanned specimen books. This plugin is meant to
become the home of that core, with the foundry building on it; it adds what any image needs: preparing screenshots and photos, and separating letters that
overhang one another.

Tests: `uv run --with pytest --with pillow --with numpy --with pyyaml --with "fonttools[ufo]" --with ufoLib2 --with skia-pathops --with svgelements pytest`

MIT.
