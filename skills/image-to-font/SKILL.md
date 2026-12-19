---
name: image-to-font
description: Use when someone has an image of letters and wants a font from it, such as "turn this into a font", "trace these letters", "make a font from this scan, photo or screenshot", "revive this old typeface" or "/image-to-font". It finds the letters in the image, traces each one, and delivers a font with only the letters the image shows, an editable UFO, and proofs laying every trace over its source.
---

# Image to font

The person gives an image of letters: a scanned page, a photo of a sign, a screenshot, their own drawing.
This skill finds each letter, traces its edge, and compiles a font. You read which letter is in which box.
You never draw a letter: every outline is traced from the image by the scripts.

What comes out is a **strike**, not a finished typeface: only the letters the image shows, spaced by
machine, with no kerning. It comes with a UFO, the editable source a type designer opens in a font editor
to finish. Say this at the start, in plain words, so nobody expects a complete font:
"You'll get a font with just the letters in your image, roughly spaced, plus a source file you can finish
in a font editor."

Paths here (`scripts/`, `references/`) are relative to the folder holding this SKILL.md. Run the
script by its full path from wherever the person's files are, with [uv](https://docs.astral.sh/uv/),
which fetches Python and the libraries by itself: `uv run <skill folder>/scripts/itf.py <command>
<project> …`. Below it is written `itf.py` for short. Every command prints JSON and reads
`--help`. Write the command out each time or wrap it in a shell function; a variable holding
`uv run …/itf.py` is not split into words by zsh and fails. Two programs must be on the machine: `uv` and `potrace` (`brew install potrace`,
`apt install potrace`, `choco install potrace`). If `glyph-tracer` is installed it is used instead of
potrace for the outlines and gives a better edge; do not ask the person to install it.

You must be able to look at images: the image, the survey sheet, the band pictures and the proofs.
If you cannot open an image file, say so at the start and have the person read each band picture to
you, then label it with `--by human`. Never label a band you have not seen.

## Steps

1. **Ask once.** In one message ask for: the image or images, a name for the font, and where the image
   is from (a book and year, a sign they photographed, their own drawing). Record what they say with
   `--source` and `--date`; leave it blank if they don't say. It is a record, written into the font, of
   what the maker stated. It is not a test the image has to pass.
   Done when you have the image, a name, and the source or a blank.

2. **Look, then add.** Open the image yourself first. A project holds one typeface at a time: if the
   image shows several, or has lettering mixed with pictures, a border or a second column, pick the
   part to use and pass `--crop x0,y0,x1,y1`. Then
   `itf.py add <project> <image> --source "…" --date "…"`. It lays transparency on white, inverts light
   letters on a dark ground, and enlarges small images; the output says which. More images of the same
   typeface: `add` again, and each becomes the next page.
   Done when `add` has printed the page's record and you have told the person what was prepared.

3. **Survey.** `itf.py survey <project> --page 1`. It finds each line of letters (a band) and a box
   round each letter, and writes a numbered sheet of the page and one picture per band. Open the sheet.
   Every letter you want should sit in one box of its own. If lines are missing, lower
   `--min-line-height`; if captions and small print were picked up, raise it. What the survey cannot
   separate, and what to do: `references/survey.md`.
   Done when the sheet shows a box round each letter of the lines you will use.

4. **Read.** For each band, open its picture and write what it says, one token per numbered box:
   `itf.py label <project> --page 1 --band 2 --text "Hamburg fonts" --line main`. Tokens and hard cases
   are in `references/reading.md`. Start with the band whose letters are largest: the first time a letter
   is read it becomes the font's letter, later ones are kept as unencoded alternates. `--line` names a
   size of lettering; bands printed at the same size share a name. The count of tokens must equal the
   count of boxes, and the command refuses otherwise. Read from the picture, never from memory of what
   the text ought to say. A wrong label on a good outline is the worst mistake this skill can make.
   Done when every band you are using is labeled and `itf.py status <project>` lists the letters.

5. **Build.** `itf.py build <project>`. It cuts each letter out, traces it, puts the letters on a
   shared baseline and scale, spaces them from the gaps in the image, compiles OTF and TTF, and writes
   the proofs. The output lists every warning.
   Done when it exits 0 and you have the list of warnings.

6. **Check with your eyes.** Open `proofs/overlays.png` (each letter's ink against its trace: orange is
   ink the trace missed, blue is trace with no ink under it) and each `proofs/line_*.jpg` (the line in
   the image over the same words set in the new font). Go through every warning in the build output;
   `references/checks.md` says what each means and which step fixes it. To read a band again:
   `itf.py unlabel <project> --band N`, `label`, `build`.
   Done when you have looked at every overlay and every line, and each warning is fixed or written down
   to tell the person.

7. **Name it.** `itf.py set <project> family_name "…"`, and `designer`, `copyright`, `license.text`,
   `license.url` only with the words the person gives you. The font carries no licence unless they
   choose one; do not pick one for them. Rebuild with `--stages matrix,proof`.
   Done when the font's name is theirs.

## Hand-off

Tell the person, in this order: what was made (name, how many letters, which ones); what is missing from
A–Z, a–z and 0–9 (`status` prints it); the warnings left and what they mean for those letters; that the
spacing is automatic and there is no kerning; where the files are (`dist/` fonts, `ufo/` source,
`proofs/index.html`); and how to take it further (`references/finishing.md`). Show them a line proof.

## Never

- Draw, redraw or "fix" an outline yourself, or write SVG or glyph data by hand. Outlines come from the
  trace. A bad trace is fixed with a better image or crop, or by the person in a font editor.
- Guess a letter you cannot read. Use `?` and it gets no glyph.
- Make up letters the image doesn't show, or copy them in from another font, to fill the alphabet.
- Say a check passed that you did not look at in this session.
- Put a source, date, designer, copyright or licence in the font that the person did not state.
- Run `build --fresh` once the person has edited the UFO: it deletes their work.

## Files

- `scripts/itf.py`: the one command. `scripts/foundry/`: the stages it runs (add, survey, label, cut,
  cast, sort, justify, matrix, proof).
- `references/survey.md`, `reading.md`, `checks.md`, `finishing.md`.
