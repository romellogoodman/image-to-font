"""cast — vectorize cut glyphs.

Two engines, both run locally:
  potrace       deterministic trace of the black-and-white cut. Always run.
  glyph-tracer  reads the ink edge from the image's gray values, with the cut
                saying which ink is the letter. Used for the font when installed
                (https://github.com/romellogoodman/glyph-tracer); potrace stays as the control.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from PIL import Image

from .face import Face, fname
from .outline import path_stats, svg_to_path

# glyph-tracer runs with its defaults: `trace <scan crop> --mask <cut>`.
GLYPH_TRACER_ARGS = ["trace", "<scan>", "--mask", "<cut>"]
POTRACE_ARGS = ["--svg", "--turdsize", "2", "--alphamax", "1.0", "--opttolerance", "0.2"]


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _glyph_list(face: Face, glyphs: list[str] | None) -> list[str]:
    if glyphs:
        return glyphs
    return [e.glyph for e in face.read_manifest()]


def cast_potrace(face: Face, glyphs: list[str] | None = None) -> dict:
    face.ensure_layout()
    potrace = shutil.which("potrace")
    if not potrace:
        raise RuntimeError("potrace not found on PATH (brew install potrace)")
    version = subprocess.run([potrace, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    results = []
    for g in _glyph_list(face, glyphs):
        png = face.glyphs / f"{fname(g)}.png"
        pbm = face.svg_potrace / f"{fname(g)}.pbm"
        svg = face.svg_potrace / f"{fname(g)}.svg"
        Image.open(png).convert("1").save(pbm)
        t0 = time.time()
        subprocess.run([potrace, *POTRACE_ARGS, "-o", str(svg), str(pbm)], check=True)
        dt = time.time() - t0
        pbm.unlink()
        stats = path_stats(svg_to_path(svg))
        rec = {"glyph": g, "engine": "potrace", "version": version, "args": POTRACE_ARGS,
               "input": str(png.relative_to(face.dir)), "input_sha256": _sha256(png),
               "output": str(svg.relative_to(face.dir)), "seconds": round(dt, 3), **stats}
        face.log_event("cast", **rec)
        results.append(rec)
    return {"face": face.name, "cast": results}


def gray_cut(face: Face, info: dict, page: Image.Image) -> Image.Image:
    """The scan under a cut: the page's gray values in the cut PNG's frame
    (the tight ink box plus its pad), pixel for pixel. Where the frame runs
    off the page it is paper."""
    x0, y0 = info["tight_box_page"][0] - info["pad"], info["tight_box_page"][1] - info["pad"]
    w, h = info["cut_size"]
    out = Image.new("L", (w, h), 255)
    box = (max(0, x0), max(0, y0), min(page.width, x0 + w), min(page.height, y0 + h))
    out.paste(page.crop(box), (box[0] - x0, box[1] - y0))
    return out


def cast_glyph_tracer(face: Face, glyphs: list[str] | None = None) -> dict:
    """Trace each cut with glyph-tracer (https://github.com/romellogoodman/glyph-tracer).
    It is given the scan's gray values in the cut's frame, cropped losslessly
    from the leaf, and the cut itself as the mask of which ink is the letter."""
    from .cut import load_page
    face.ensure_layout()
    tracer = os.environ.get("GLYPH_TRACER") or shutil.which("glyph-tracer")
    if not tracer:
        raise RuntimeError("glyph-tracer not found on PATH (or set GLYPH_TRACER to the binary)")
    version = subprocess.run([tracer, "--version"], capture_output=True, text=True).stdout.strip()
    pages: dict[int, Image.Image] = {}
    results = []
    for g in _glyph_list(face, glyphs):
        info = face.glyph_info(g)
        png = face.glyphs / f"{fname(g)}.png"
        gray = face.svg_glyph_tracer / f"{fname(g)}.gray.png"
        svg = face.svg_glyph_tracer / f"{fname(g)}.svg"
        if info["leaf"] not in pages:
            pages[info["leaf"]] = load_page(face, info["leaf"])
        gray_cut(face, info, pages[info["leaf"]]).save(gray)
        t0 = time.time()
        r = subprocess.run([tracer, "trace", str(gray), "--mask", str(png), "--output", str(svg), "--json"],
                           capture_output=True, text=True)
        dt = time.time() - t0
        gray_sha = _sha256(gray)
        gray.unlink()
        if r.returncode != 0:
            # A cut it finds no letter in (a sliver of page-edge shadow, a two-pixel speck):
            # recorded, and `sort` takes that glyph from the potrace control instead.
            svg.unlink(missing_ok=True)
            try:
                why = json.loads(r.stderr.strip().splitlines()[-1]).get("reason")
            except (ValueError, IndexError):
                why = None
            if why != "no_ink":
                raise RuntimeError(f"glyph-tracer failed on {face.name}/{g}: {r.stderr.strip()[-500:]}")
            rec = {"glyph": g, "engine": "glyph-tracer", "version": version, "args": GLYPH_TRACER_ARGS,
                   "input": str(png.relative_to(face.dir)), "input_sha256": _sha256(png),
                   "failed": why, "fallback": "potrace"}
            face.log_event("cast", **rec)
            results.append(rec)
            continue
        stats = path_stats(svg_to_path(svg))
        rec = {"glyph": g, "engine": "glyph-tracer", "version": version, "args": GLYPH_TRACER_ARGS,
               "input": str(png.relative_to(face.dir)), "input_sha256": _sha256(png),
               "scan": {"leaf": info["leaf"], "frame": "tight_box_page less pad, cut_size", "sha256": gray_sha},
               "output": str(svg.relative_to(face.dir)), "seconds": round(dt, 3), **stats}
        face.log_event("cast", **rec)
        results.append(rec)
    return {"face": face.name, "cast": results}


def _fit_to_box(path, target_bbox: tuple[int, int, int, int]) -> tuple[float, float, float, float]:
    """Transform mapping the path's bounds onto target_bbox (uniform-ish: separate sx, sy)."""
    l, t, r, b = path.bounds
    tx0, ty0, tx1, ty1 = target_bbox
    sx = (tx1 - tx0) / (r - l)
    sy = (ty1 - ty0) / (b - t)
    return (sx, sy, tx0 - l * sx, ty0 - t * sy)
