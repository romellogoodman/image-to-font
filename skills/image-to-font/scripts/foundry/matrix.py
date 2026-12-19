"""matrix — assemble the UFO's metadata and compile dist/ with fontmake.

What the font says about itself is only what the project's face.yaml says:
where the images came from as the person stated it, and a licence only if
they chose one. The same record goes inside the font (the ITFR table) and
beside it (dist/<name>-provenance.json).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import ufoLib2
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables.DefaultTable import DefaultTable

from .face import Face
from .sort import ufo_path

def family_name(face: Face, data: dict) -> str:
    return data.get("family_name") or " ".join(w.capitalize() for w in face.name.split("-"))


def ensure_boilerplate_glyphs(font: ufoLib2.Font, upm: int, cap: int) -> None:
    if ".notdef" not in font:
        g = font.newGlyph(".notdef")
        g.width = int(upm * 0.5)
        pen = g.getPen()
        m = int(upm * 0.05)
        for x0, y0, x1, y1 in ((m, 0, g.width - m, cap), (2 * m, m, g.width - 2 * m, cap - m)):
            pen.moveTo((x0, y0)); pen.lineTo((x1, y0)); pen.lineTo((x1, y1)); pen.lineTo((x0, y1)); pen.closePath()
    if "space" not in font:
        g = font.newGlyph("space")
        g.unicodes = [0x20]
        g.width = int(upm * 0.25)


def provenance(face: Face, data: dict, font: ufoLib2.Font) -> dict:
    """Where every glyph came from, small enough to ship inside the font."""
    src = data.get("source", {})
    manifest = {e.glyph: e for e in face.read_manifest()}
    lines = {(l["leaf"], l["line"]): l["text"] for l in data.get("specimen_lines", [])}
    glyphs = {}
    for g in font:
        if g.name in (".notdef", "space"):
            continue
        srt = g.lib.get("com.phantomfoundry.sort", {})
        rec = {"unicode": f"U+{g.unicodes[0]:04X}" if g.unicodes else None}
        if g.name in manifest:
            e = manifest[g.name]
            info = face.glyph_info(g.name)
            rec.update(origin="traced", engine=srt.get("engine"), page=e.leaf,
                       line=e.line, appears_in=lines.get((e.leaf, e.line)),
                       box_px=info["tight_box_page"], trace_sha256=srt.get("source_sha256"))
        else:
            rec["origin"] = "added by hand"
        glyphs[g.name] = rec
    return {
        "generator": "image-to-font", "name": face.name, "version": data.get("version"),
        "source": {"stated_by_the_maker": True, "pages": src.get("pages", [])},
        "lines_read": data.get("specimen_lines", []),
        "coordinates": "box_px is [x0, y0, x1, y1] on the working page (the image after `prepared`)",
        "glyphs": glyphs,
    }


TABLE = "ITFR"   # image-to-font record: a JSON blob, read with `ttx -t ITFR font.otf`


def build_epoch() -> int:
    return int(os.environ.get("SOURCE_DATE_EPOCH") or time.time())


def embed_provenance(font_path, prov: dict) -> None:
    tt = TTFont(font_path, recalcTimestamp=False)   # keep fontmake's SOURCE_DATE_EPOCH stamp
    table = DefaultTable(TABLE)
    table.data = json.dumps(prov, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    tt[TABLE] = table
    tt.save(font_path)


def matrix(face: Face, formats: list[str]) -> dict:
    data = face.load()
    metrics = data["metrics"]
    upm, cap = metrics["upm"], metrics["cap_height"]
    src = data.get("source", {})
    font = ufoLib2.Font.open(ufo_path(face))
    info = font.info
    fam = family_name(face, data)
    info.familyName = fam
    info.styleName = "Regular"
    info.unitsPerEm = upm
    info.capHeight = cap
    info.xHeight = metrics.get("x_height", int(cap * 0.72))
    info.ascender = metrics.get("ascender", int(cap * 1.1))
    info.descender = metrics.get("descender", -int(cap * 0.3))
    ver = str(data.get("version", "0.1.0")).split(".")
    info.versionMajor, info.versionMinor = int(ver[0]), int(ver[1]) if len(ver) > 1 else 0
    info.openTypeNameVersion = f"Version {data.get('version', '0.1.0')}"
    pages = src.get("pages", [])
    said = "; ".join(dict.fromkeys(
        " ".join(x for x in (p.get("source"), f"({p['date']})" if p.get("date") else "") if x)
        for p in pages if p.get("source")))
    info.openTypeNameDescription = (
        f"Letters traced from {len(pages)} image{'s' if len(pages) != 1 else ''} with image-to-font. "
        + (f"Source, as stated by the maker: {said}. " if said else "Source of the images: not stated. ")
        + "Only the letters the images show; machine-spaced, not kerned. "
          "The ITFR table records the image and pixel box each letter came from.")
    if data.get("designer"):
        info.openTypeNameDesigner = data["designer"]
    lic = data.get("license") or {}
    if lic.get("text"):
        info.openTypeNameLicense = lic["text"]
    if lic.get("url"):
        info.openTypeNameLicenseURL = lic["url"]
    if data.get("copyright"):
        info.copyright = data["copyright"]
    from .cut import printed_text
    have = {u for g in font for u in g.unicodes}
    covered = [printed_text(l["text"]) for l in data.get("specimen_lines", [])
               if all(ord(c) in have for c in printed_text(l["text"]) if not c.isspace())]
    if covered:
        info.openTypeNameSampleText = max(covered, key=len)
    ensure_boilerplate_glyphs(font, upm, cap)
    font.save(ufo_path(face), overwrite=True)

    face.dist.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "fontmake", "-u", str(ufo_path(face)), "-o", *formats,
           "--output-dir", str(face.dist), "--verbose", "WARNING"]
    epoch = build_epoch()
    subprocess.run(cmd, check=True, env={**os.environ, "SOURCE_DATE_EPOCH": str(epoch)})
    built = sorted(p.name for p in face.dist.iterdir() if p.suffix in (".otf", ".ttf"))
    prov = provenance(face, data, font)
    for name in built:
        embed_provenance(face.dist / name, prov)
    (face.dist / f"{face.name}-provenance.json").write_text(json.dumps(prov, indent=2))
    ver = subprocess.run([sys.executable, "-m", "fontmake", "--version"], capture_output=True, text=True).stdout.strip()
    rec = {"family": fam, "version": data.get("version", "0.1.0"),
           "formats": formats, "built": built, "glyphs": sorted(font.keys()), "fontmake": ver,
           "source_date_epoch": epoch}
    face.log_event("matrix", **rec)
    return {"face": face.name, **rec}
