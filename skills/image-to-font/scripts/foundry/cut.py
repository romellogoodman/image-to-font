"""cut — punchcutting: crop individual glyphs out of specimen scans.

The manifest gives a rough box per glyph (page pixel coords). cut binarizes
that region, flood-fills the ink component nearest the box center, adds any
other components stacked in the same columns (an i's dot), and tightens the
crop to that ink. Three files are kept per glyph:

  glyphs/<glyph>_raw.jpg   the untouched grayscale crop (the specimen)
  glyphs/<glyph>.png       the binarized, isolated glyph on white (the cut)
  glyphs/<glyph>.json      tight bbox in page coords, threshold, ink stats

`survey` is the step before the manifest: it finds the display lines on a
leaf and the letters on each line by ink projection, and draws a numbered
sheet so a person can name the boxes instead of measuring them.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .face import Face, GlyphEntry, fname


def otsu_threshold(im: Image.Image) -> int:
    hist = im.histogram()
    total = sum(hist)
    sum_all = sum(i * h for i, h in enumerate(hist))
    sum_b = 0.0
    w_b = 0
    best_t, best_var, last_t = 128, -1.0, 128
    for t in range(256):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b = sum_b / w_b
        m_f = (sum_all - sum_b) / w_f
        var = w_b * w_f * (m_b - m_f) ** 2
        if var > best_var:
            best_var, best_t, last_t = var, t, t
        elif var == best_var:
            last_t = t
    # A clean digital image has nothing between its black and its white, so every
    # threshold in that gap scores the same: take the middle of it, not its edge
    # (the edge of a pure black-and-white image is 0, and nothing is darker than 0).
    return (best_t + last_t + 1) // 2


def find_seed(binary: Image.Image, cx: int, cy: int, max_r: int = 400) -> tuple[int, int]:
    """Spiral outward from (cx, cy) to the nearest ink pixel."""
    px = binary.load()
    w, h = binary.size
    if px[cx, cy] == 0:
        return cx, cy
    for r in range(1, max_r):
        for dx in range(-r, r + 1):
            for dy in (-r, r):
                x, y = cx + dx, cy + dy
                if 0 <= x < w and 0 <= y < h and px[x, y] == 0:
                    return x, y
        for dy in range(-r + 1, r):
            for dx in (-r, r):
                x, y = cx + dx, cy + dy
                if 0 <= x < w and 0 <= y < h and px[x, y] == 0:
                    return x, y
    raise RuntimeError("no ink found near box center")


def _runs(flags: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) index runs where flags is true."""
    out = []
    start = None
    for i, f in enumerate(flags):
        if f and start is None:
            start = i
        elif not f and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(flags)))
    return out


def stem_width_px(mask: np.ndarray, min_run: int = 3) -> int | None:
    """Rough stem width: for each row, the narrowest solid ink run (a vertical
    stem's cross-section beats a bar's full width); then the 25th percentile
    over rows, so bars, arms and the closed tops of round letters — rows
    with only wide runs — don't set the figure. Comparable across letters
    cut at the same size; a diagonal reads a little wide."""
    mins = []
    for row in mask:
        runs = [b - a for a, b in _runs(row) if b - a >= min_run]
        if runs:
            mins.append(min(runs))
    return int(np.percentile(mins, 25)) if mins else None


def stacked_piece(piece_y: tuple[int, int], main_y: tuple[int, int], piece_px: int, main_px: int,
                  min_fraction: float = 0.05) -> bool:
    """Does a second ink component belong to the glyph? Yes if it sits wholly
    above the main component (an i-dot, a detached accent) or is at least
    `min_fraction` of its ink (a broken stroke). A small mark beside or below
    the letter is a speck: nothing in the Latin alphabet hangs a dot under a
    letter, and a speck under the last line of a page is common."""
    a0, a1 = piece_y
    b0, b1 = main_y
    wholly_above = a1 <= b0
    return wholly_above or piece_px >= min_fraction * main_px


def _component(binary: np.ndarray, seed: tuple[int, int]) -> np.ndarray:
    """Boolean mask of the 4-connected ink component containing seed (x, y)."""
    # .copy(): fromarray images are read-only and floodfill would silently no-op
    im = Image.fromarray(np.where(binary, 0, 255).astype(np.uint8)).copy()
    ImageDraw.floodfill(im, seed, 128, thresh=0)
    return np.asarray(im) == 128


def load_page(face: Face, leaf: int) -> Image.Image:
    """The source image as 8-bit grayscale, dark letters on light (`add` saw to that)."""
    return Image.open(face.specimen(leaf)).convert("L")


def add(face: Face, image: str, source: str = "", date: str = "", note: str = "",
        scale: float = 0.0, crop: tuple[int, int, int, int] | None = None) -> dict:
    """Bring an image into the project as its next page. Any format Pillow opens.
    Transparency is laid on white; light letters on a dark ground are inverted;
    a small image is enlarged so the letters are tall enough to trace. The
    original is kept beside the working page, and what was done is recorded.
    `source` is where the person says the image is from: recorded as said, not checked."""
    import hashlib, shutil
    face.ensure_layout()
    src = Path(image)
    data = face.load()
    pages = data.setdefault("source", {}).setdefault("pages", [])
    n = 1 + max([p["page"] for p in pages], default=0)
    im = Image.open(src)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, "white")
        im = Image.alpha_composite(bg, im)
    im = im.convert("L")
    did = []
    if crop:
        im = im.crop(crop); did.append(f"cropped to {list(crop)}")
    t = otsu_threshold(im)
    if (np.asarray(im) < t).mean() > 0.5:             # more dark than light: light letters on dark
        im = Image.eval(im, lambda v: 255 - v); did.append("inverted")
    if not scale:
        rec = survey_page(im, min_line_height=12)
        tall = max((ln["height"] for ln in rec["lines"]), default=0)
        # letters under ~200 px trace poorly: enlarge so the tallest line is about 400 px
        scale = min(8.0, round(400 / tall, 2)) if 0 < tall < 200 else 1.0
    if scale != 1.0:
        im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
        did.append(f"scaled x{scale}")
    orig = face.specimens / f"page{n:04d}_original{src.suffix.lower()}"
    shutil.copyfile(src, orig)
    im.save(face.specimen(n))
    rec = {"page": n, "file": src.name, "sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
           "size": list(im.size), "scale": scale, "prepared": did,
           "source": source, "date": date, "note": note}
    pages.append(rec)
    data["source"]["leaves"] = [p["page"] for p in pages]
    face.save(data)
    face.log_event("add", **rec)
    return rec


# `label` pads a survey box by this much above and below the letter's ink;
# a piece of ink that lies wholly inside that padding belongs to the line
# above or below (a footer under the last line), never to the letter.
LABEL_PAD_X, LABEL_PAD_Y = 3, 20


def main_component(binary: np.ndarray) -> tuple[np.ndarray, tuple[int, int]]:
    """The letter in a box: the largest ink component that does not touch the
    box's left or right edge. A neighbor poking in touches an edge; a speck in
    a U's counter is nearest the center but tiny. Falls back to the largest
    component of all, then to the nearest ink to the center."""
    h, w = binary.shape
    remaining = binary.copy()
    best, best_px, best_seed = None, 0, None
    fallback, fallback_px, fallback_seed = None, 0, None
    while remaining.any():
        y, x = map(int, np.argwhere(remaining)[0])
        comp = _component(binary, (x, y))
        remaining &= ~comp
        px = int(comp.sum())
        cys, cxs = np.nonzero(comp)
        touches = cxs.min() == 0 or cxs.max() == w - 1
        if not touches and px > best_px:
            best, best_px, best_seed = comp, px, (x, y)
        if px > fallback_px:
            fallback, fallback_px, fallback_seed = comp, px, (x, y)
    if best is not None:
        return best, best_seed
    if fallback is not None:
        return fallback, fallback_seed
    bin_im = Image.fromarray(np.where(binary, 0, 255).astype(np.uint8)).copy()
    seed = find_seed(bin_im, w // 2, h // 2)
    return _component(binary, seed), seed


def cut_glyph(face: Face, entry: GlyphEntry, pad_frac: float = 0.06, stack_slack: float = 0.15,
              page: Image.Image | None = None) -> dict:
    if page is None:
        page = load_page(face, entry.leaf)
    box = (entry.x, entry.y, entry.x + entry.w, entry.y + entry.h)
    raw = page.crop(box)
    raw.save(face.glyphs / f"{fname(entry.glyph)}_raw.jpg", quality=90)   # the specimen crop; JPEG at scale

    t = otsu_threshold(raw)
    binary = np.asarray(raw) < t                      # True = ink
    main, seed = main_component(binary)
    ys, xs = np.nonzero(main)
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    slack = int(round((x1 - x0) * stack_slack))
    lo, hi = max(0, x0 - slack), min(raw.width, x1 + slack)

    # Other components in the main component's columns may belong to the same
    # glyph. A dot sits above or below its stem (no vertical overlap); a broken
    # stroke is a substantial piece. A small mark beside the letter is a paper
    # speck: recorded, not cut. See stacked_piece().
    component = main.copy()
    extras, specks = [], []
    my0, my1 = int(ys.min()), int(ys.max()) + 1
    remaining = binary & ~component
    remaining[:, :lo] = False
    remaining[:, hi:] = False
    while remaining.any():
        y, x = map(int, np.argwhere(remaining)[0])
        comp = _component(binary, (x, y))
        remaining &= ~comp
        cys, cxs = np.nonzero(comp)
        if cxs.min() < lo or cxs.max() >= hi or cxs.min() == 0 or cxs.max() == raw.width - 1:
            continue                                  # a neighbor poking into the box, not ours
        rec = {"box": [int(cxs.min()) + entry.x, int(cys.min()) + entry.y,
                       int(cxs.max()) + 1 + entry.x, int(cys.max()) + 1 + entry.y],
               "pixels": int(comp.sum())}
        inside_pad = cys.max() < LABEL_PAD_Y or cys.min() >= raw.height - LABEL_PAD_Y
        if inside_pad:
            continue                                  # the neighboring line's ink, not ours
        if stacked_piece((int(cys.min()), int(cys.max()) + 1), (my0, my1), rec["pixels"], int(main.sum())):
            extras.append(rec)
            component |= comp
        else:
            specks.append(rec)

    ys, xs = np.nonzero(component)
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    pad = int(round((y1 - y0) * pad_frac))
    mask = component[y0:y1, x0:x1]
    out_w, out_h = mask.shape[1] + 2 * pad, mask.shape[0] + 2 * pad
    cut = np.full((out_h, out_w), 255, dtype=np.uint8)
    cut[pad:pad + mask.shape[0], pad:pad + mask.shape[1]][mask] = 0
    Image.fromarray(cut).save(face.glyphs / f"{fname(entry.glyph)}.png")

    info = {
        "glyph": entry.glyph, "unicode": entry.unicode, "leaf": entry.leaf,
        "line": entry.line, "band": entry.band, "category": entry.category,
        "rough_box": list(box),
        "tight_box_page": [entry.x + x0, entry.y + y0, entry.x + x1, entry.y + y1],
        "pad": pad, "cut_size": [out_w, out_h],
        "threshold": t, "seed": [entry.x + seed[0], entry.y + seed[1]],
        "components": 1 + len(extras), "extra_components": extras, "specks": specks,
        "ink_pixels": int(mask.sum()), "ink_height_px": y1 - y0, "ink_width_px": x1 - x0,
        "stem_px": stem_width_px(mask),
    }
    (face.glyphs / f"{fname(entry.glyph)}.json").write_text(json.dumps(info, indent=2))
    face.log_event("cut", **info)
    return info


def cut(face: Face, glyphs: list[str] | None = None) -> dict:
    face.ensure_layout()
    entries = face.read_manifest()
    if glyphs:
        entries = [e for e in entries if e.glyph in glyphs]
    pages: dict[int, Image.Image] = {}
    out = []
    for e in entries:
        if e.leaf not in pages:
            pages[e.leaf] = load_page(face, e.leaf)
        out.append(cut_glyph(face, e, page=pages[e.leaf]))
    return {"face": face.name, "cut": out}


def split_overhang(sub: np.ndarray, x_off: int, min_width: int) -> list[tuple[int, int]]:
    """A run of inked columns is usually one letter. Where one letter overhangs
    the next without touching it (an f over an o, a T over an a, italics) the
    columns never go blank, so look at the ink itself: separate pieces that sit
    side by side are separate letters; pieces stacked in the same columns (an
    i's dot, a colon) are one. Returns [x0, x1) spans in page columns; their
    boxes may overlap, which `cut` expects."""
    whole = [(x_off, x_off + sub.shape[1])]
    remaining = sub.copy()
    total = int(sub.sum())
    pieces = []
    while remaining.any():
        y, x = map(int, np.argwhere(remaining)[0])
        comp = _component(sub, (x, y))
        remaining &= ~comp
        px = int(comp.sum())
        if px < 0.02 * total:
            continue                                  # a speck: not worth a box
        xs = np.nonzero(comp.any(axis=0))[0]
        pieces.append([int(xs.min()), int(xs.max()) + 1, px])
        if len(pieces) > 12:
            return whole
    if len(pieces) < 2:
        return whole
    pieces.sort()
    groups = [pieces[0]]
    for a, b, px in pieces[1:]:
        g = groups[-1]
        overlap = min(g[1], b) - max(g[0], a)
        if overlap > 0.5 * min(g[1] - g[0], b - a):   # stacked: the same letter
            g[0], g[1], g[2] = min(g[0], a), max(g[1], b), g[2] + px
        else:
            groups.append([a, b, px])
    # A letter beside a letter is ink of the same order. A small piece beside a big one
    # is a chip off it (the worn arm of a T, a broken serif): leave the letter whole.
    biggest = max(g[2] for g in groups)
    if len(groups) < 2 or any(b - a < min_width or px < 0.2 * biggest for a, b, px in groups):
        return whole
    return [(x_off + a, x_off + b) for a, b, _ in groups]


def survey_page(page: Image.Image, min_line_height: int = 150, min_letter_width: int = 12,
                min_row_ink: int = 3) -> dict:
    """Find display lines and letter boxes on a page by ink projection.

    Rows with ink form bands; bands at least `min_line_height` tall are
    display lines (captions and running heads fall below it). Within a band,
    columns with ink form letters, split at the blank columns between them.
    Pure geometry: the same function surveys one leaf for a face and every
    leaf of a book for the catalog.
    """
    t = otsu_threshold(page)
    ink = np.asarray(page) < t
    row_ink = ink.sum(axis=1)
    bands = [(a, b) for a, b in _runs(row_ink >= min_row_ink) if b - a >= min_line_height]

    lines = []
    n = 0
    for i, (y0, y1) in enumerate(bands):
        cols = ink[y0:y1].sum(axis=0)
        letters = []
        spans = []
        for x0, x1 in _runs(cols > 0):
            if x1 - x0 < min_letter_width:
                continue
            spans.extend(split_overhang(ink[y0:y1, x0:x1], x0, min_letter_width))
        for x0, x1 in spans:
            sub = ink[y0:y1, x0:x1]
            rows = np.nonzero(sub.any(axis=1))[0]
            n += 1
            letters.append({"n": n, "x": int(x0), "y": int(y0 + rows.min()),
                            "w": int(x1 - x0), "h": int(rows.max() - rows.min() + 1),
                            "ink": int(sub.sum())})
        lines.append({"band": i + 1, "y0": int(y0), "y1": int(y1), "height": int(y1 - y0),
                      "letters": letters})
    return {"threshold": t, "page_size": list(page.size), "lines": lines}


def survey_sheet(page: Image.Image, lines: list[dict], width: int = 1400) -> Image.Image:
    """The page at reduced size with every band and numbered letter box drawn."""
    scale = width / page.width
    sheet = page.convert("RGB").resize((width, int(page.height * scale)))
    d = ImageDraw.Draw(sheet)
    for ln in lines:
        d.rectangle((0, ln["y0"] * scale, sheet.width - 1, ln["y1"] * scale), outline=(0, 150, 210), width=2)
        for L in ln["letters"]:
            bx = (L["x"] * scale, L["y"] * scale, (L["x"] + L["w"]) * scale, (L["y"] + L["h"]) * scale)
            d.rectangle(bx, outline=(225, 0, 130), width=2)
            d.text((bx[0] + 3, bx[1] + 3), str(L["n"]), fill=(225, 0, 130))
    return sheet


def band_crop(page: Image.Image, band: dict, width: int = 1600, margin_frac: float = 0.25) -> Image.Image:
    """One band, cropped with a margin, letter boxes numbered 1..n left to
    right — the picture a reader (a person or an agent) turns into text, one
    character per box."""
    L = band["letters"]
    if not L:
        return Image.new("RGB", (10, 10), "white")
    m = int(band["height"] * margin_frac)
    x0 = max(0, min(b["x"] for b in L) - m); x1 = min(page.width, max(b["x"] + b["w"] for b in L) + m)
    y0 = max(0, band["y0"] - m); y1 = min(page.height, band["y1"] + m)
    crop = page.crop((x0, y0, x1, y1)).convert("RGB")
    scale = min(1.0, width / crop.width)
    if scale < 1.0:
        crop = crop.resize((int(crop.width * scale), int(crop.height * scale)))
    d = ImageDraw.Draw(crop)
    for i, b in enumerate(L, 1):
        bx = ((b["x"] - x0) * scale, (b["y"] - y0) * scale, (b["x"] + b["w"] - x0) * scale, (b["y"] + b["h"] - y0) * scale)
        d.rectangle(bx, outline=(225, 0, 130), width=1)
        d.text((bx[0] + 2, bx[3] + 2), str(i), fill=(225, 0, 130))
    return crop


def survey(face: Face, leaf: int, min_line_height: int = 150, min_letter_width: int = 12,
           min_row_ink: int = 3) -> dict:
    """Survey one fetched leaf of a face. Writes specimens/leaf<N>_survey.json
    and a numbered sheet PNG; the numbers are what `label` turns into manifest rows."""
    face.ensure_layout()
    page = load_page(face, leaf)
    rec = survey_page(page, min_line_height, min_letter_width, min_row_ink)
    sheet_path = face.specimens / f"leaf{leaf:04d}_survey.png"
    survey_sheet(page, rec["lines"]).save(sheet_path)
    rec = {"leaf": leaf, **rec, "sheet": str(sheet_path.relative_to(face.dir))}
    (face.specimens / f"leaf{leaf:04d}_survey.json").write_text(json.dumps(rec, indent=2))
    face.log_event("survey", leaf=leaf, threshold=rec["threshold"], bands=len(rec["lines"]),
                   letters=sum(len(ln["letters"]) for ln in rec["lines"]))
    return rec


# Glyph naming for non-letters (AGL names); letters are named by themselves.
_NAMES = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five",
          "6": "six", "7": "seven", "8": "eight", "9": "nine", "&": "ampersand",
          ".": "period", ",": "comma", "-": "hyphen", "'": "quotesingle", "!": "exclam",
          "?": "question", "~": "asciitilde", "[": "bracketleft", "]": "bracketright", "\\": "backslash",
          "(": "parenleft", ")": "parenright", "/": "slash", "\"": "quotedbl", "%": "percent", "@": "at",
          "#": "numbersign", "*": "asterisk", "+": "plus", "=": "equal", "é": "eacute", "É": "Eacute",
          "Æ": "AE", "æ": "ae", "Œ": "OE", "œ": "oe", ":": "colon", ";": "semicolon", "$": "dollar",
          "ä": "adieresis", "ö": "odieresis", "ü": "udieresis", "ß": "germandbls",
          "Ä": "Adieresis", "Ö": "Odieresis", "Ü": "Udieresis", "ſ": "longs",
          "Ǝ": "Ereversed"}   # a wood block printed backwards on leaf 892 (U+018E)


def category_of(ch: str) -> str:
    if ch.isupper():
        return "cap"
    if ch.islower():
        return "lower"
    if ch.isdigit():
        return "figure"
    return "punct"


def reading_tokens(text: str) -> list[str]:
    """One token per survey box. A letter is itself; `[fi]` is one box that
    holds several touching letters; `?` an unreadable box; `~` a box that is
    not a letter (a speck, a rule end). Spaces separate words and have no box.
    A backslash makes the next character itself: `\\?` is a question mark."""
    out, i = [], 0
    while i < len(text):
        c = text[i]
        if c.isspace():
            i += 1
        elif c == "\\" and i + 1 < len(text):
            out.append(text[i:i + 2])                 # \? \~ \[ \] \\ : that character itself
            i += 2
        elif c == "[":
            j = text.index("]", i)
            out.append(text[i:j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return out


def printed_text(reading: str) -> str:
    """The reading as the words on the page: brackets opened, skips dropped."""
    return "".join(t[1] if t.startswith("\\") and len(t) == 2 else t.strip("[]")
                   for t in re.findall(r"\\.|\[[^\]]*\]|\s+|.", reading) if t != "~")


def label(face: Face, leaf: int, band: int, text: str, line: str,
          pad_x: int = LABEL_PAD_X, pad_y: int = LABEL_PAD_Y, by: str = "human") -> dict:
    """Turn one surveyed band into manifest rows by reading `text` across it.

    Boxes are taken left to right; spaces in `text` have no box. The first
    time a character is labeled it gets the plain glyph name; a later one is
    an alternate named <glyph>.<line>, then <glyph>.<line>_2, ... — so label
    the largest size first and the default glyph comes from the best scan.
    A box already covered by a manifest row keeps that row unchanged.
    `by` records who read the line: human, ocr, agent (or the agent's name), or
    agent+ocr (both agreed).
    """
    survey_path = face.specimens / f"leaf{leaf:04d}_survey.json"
    if not survey_path.exists():
        raise FileNotFoundError(f"run `survey --page {leaf}` first ({survey_path})")
    rec = json.loads(survey_path.read_text())
    ln = next((x for x in rec["lines"] if x["band"] == band), None)
    if ln is None:
        raise ValueError(f"leaf {leaf} has no band {band}")
    chars = reading_tokens(text)
    if len(chars) != len(ln["letters"]):
        raise ValueError(f"band {band} has {len(ln['letters'])} boxes but {text!r} has {len(chars)} characters")
    pw, ph = rec["page_size"]

    entries = face.read_manifest()
    names = {e.glyph for e in entries}
    added, kept = [], []
    for ch, L in zip(chars, ln["letters"]):
        if len(ch) == 2 and ch[0] == "\\":
            ch = ch[1]                                # an escaped ? ~ [ ] or \
        elif len(ch) != 1 or ch in "?~":
            continue                                  # not one letter in this box: no glyph from it
        # same glyph if each box holds the other's center (a hand-drawn rough box
        # can be wide enough to swallow a neighbor; its center still says which)
        cx, cy = L["x"] + L["w"] / 2, L["y"] + L["h"] / 2
        existing = next((e for e in entries if e.leaf == leaf and e.x <= cx < e.x + e.w
                         and e.y <= cy < e.y + e.h
                         and L["x"] <= e.x + e.w / 2 < L["x"] + L["w"]
                         and L["y"] <= e.y + e.h / 2 < L["y"] + L["h"]), None)
        if existing is not None:
            existing.line = existing.line or line
            existing.category = existing.category or category_of(ch)
            kept.append(existing.glyph)
            continue
        # letters and figures are named by themselves; anything else without a known name by its code point
        base = _NAMES.get(ch) or (ch if ch.isascii() and ch.isalnum() else f"uni{ord(ch):04X}")
        name = base
        if name in names:
            name = f"{base}.{line}"
            k = 2
            while name in names:
                name = f"{base}.{line}_{k}"
                k += 1
        x0, y0 = max(0, L["x"] - pad_x), max(0, L["y"] - pad_y)
        x1, y1 = min(pw, L["x"] + L["w"] + pad_x), min(ph, L["y"] + L["h"] + pad_y)
        e = GlyphEntry(name, f"{ord(ch):04X}" if name == base else "", leaf, x0, y0, x1 - x0, y1 - y0,
                       f"survey #{L['n']}, {text!r}", line, category_of(ch), str(band))
        entries.append(e)
        names.add(name)
        added.append(name)
    face.write_manifest(entries)
    data = face.load()
    sl = data.setdefault("specimen_lines", [])
    if not any(x.get("leaf") == leaf and x.get("band") == band for x in sl):
        sl.append({"leaf": leaf, "line": line, "text": text, "band": band, "by": by})
        face.save(data)
    out = {"leaf": leaf, "band": band, "line": line, "text": text, "by": by, "added": added, "kept": kept}
    face.log_event("label", **out)
    return out
