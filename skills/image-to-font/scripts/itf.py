# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = [
#   "pillow>=10.0",
#   "numpy>=2.0",
#   "pyyaml>=6.0",
#   "fonttools[ufo]>=4.50",
#   "ufoLib2>=0.16",
#   "fontmake>=3.9",
#   "skia-pathops>=0.8",
#   "svgelements>=1.9",
# ]
# ///
"""image-to-font: trace the letters in an image into a font.

  uv run itf.py <command> <project folder> [options]

  add      bring an image into the project (creates the folder)
  survey   find the lines and letter boxes on a page; writes numbered pictures to read
  label    say what a line reads, one character per numbered box
  build    cut, trace, space, compile and proof
  status   what the project has so far

Every command prints JSON. A project is plain files; see `<project>/proofs/index.html` after a build.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from foundry.face import Face, tracer  # noqa: E402


def cmd_add(a):
    from foundry.cut import add
    crop = tuple(int(v) for v in a.crop.split(",")) if a.crop else None
    return add(Face(a.project), a.image, source=a.source, date=a.date, note=a.note, scale=a.scale, crop=crop)


def cmd_survey(a):
    from foundry.cut import band_crop, load_page, survey
    face = Face(a.project)
    rec = survey(face, a.page, min_line_height=a.min_line_height, min_letter_width=a.min_letter_width)
    page = load_page(face, a.page)
    bands = []
    for ln in rec["lines"]:
        p = face.specimens / f"page{a.page:04d}_band{ln['band']}.png"
        band_crop(page, ln).save(p)
        bands.append({"band": ln["band"], "boxes": len(ln["letters"]), "height_px": ln["height"],
                      "picture": str(p)})
    return {"page": a.page, "sheet": str(face.dir / rec["sheet"]), "bands": bands}


def cmd_label(a):
    from foundry.cut import label
    return label(Face(a.project), a.page, a.band, a.text, a.line, by=a.by)


def cmd_unlabel(a):
    """Drop a band's rows so it can be read again."""
    face = Face(a.project)
    from foundry.face import fname
    from foundry.sort import ufo_path
    gone = [e.glyph for e in face.read_manifest() if e.leaf == a.page and e.band == str(a.band)]
    keep = [e for e in face.read_manifest() if e.glyph not in gone]
    dropped = len(gone)
    face.write_manifest(keep)
    # a glyph the manifest no longer names would stay in the UFO and the font: take it out, with its cut and traces
    if ufo_path(face).exists():
        import ufoLib2
        font = ufoLib2.Font.open(ufo_path(face))
        for g in gone:
            if g in font:
                del font[g]
        font.save(ufo_path(face), overwrite=True)
    for g in gone:
        for f in [*face.glyphs.glob(f"{fname(g)}.*"), *face.glyphs.glob(f"{fname(g)}_raw.*"),
                  face.svg_potrace / f"{fname(g)}.svg", face.svg_glyph_tracer / f"{fname(g)}.svg"]:
            f.unlink(missing_ok=True)
    data = face.load()
    data["specimen_lines"] = [s for s in data.get("specimen_lines", [])
                              if not (s.get("leaf") == a.page and s.get("band") == a.band)]
    face.save(data)
    face.log_event("unlabel", leaf=a.page, band=a.band, dropped=dropped)
    return {"page": a.page, "band": a.band, "dropped": dropped}


def cmd_set(a):
    """Record a fact in face.yaml: family_name, designer, copyright, version, license.text, license.url,
    or a number under metrics (metrics.spacing.straight, metrics.spacing.word)."""
    face = Face(a.project)
    data = face.load()
    node = data
    *parents, leaf = a.key.split(".")
    for k in parents:
        node = node.setdefault(k, {})
    import yaml
    value = yaml.safe_load(a.value) if a.key.startswith("metrics.") else a.value
    node[leaf] = value
    face.save(data)
    return {a.key: value}


def cmd_build(a):
    from foundry.build import build
    face = Face(a.project)
    if a.fresh:
        for d in (face.ufo, face.dist, face.proofs, face.svg_potrace, face.svg_glyph_tracer):
            shutil.rmtree(d, ignore_errors=True)
    out = build(face, a.stages.split(",") if a.stages else None)
    checks = face.proofs / "checks.json"
    if checks.exists():
        c = json.loads(checks.read_text())
        out["checks"] = {"warnings": c["warnings"], "notes": c["infos"], "letters": c["encoded"],
                         "warned": [i for i in c["items"] if i["level"] == "warn"]}
    out["fonts"] = sorted(str(p) for p in face.dist.glob("*.[ot]tf"))
    out["ufo"] = str(face.ufo / f"{face.name}.ufo")
    out["proofs"] = str(face.proofs / "index.html")
    return out


def cmd_status(a):
    face = Face(a.project)
    data = face.load()
    entries = face.read_manifest()
    have = sorted({e.char for e in entries if e.char})
    want = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    return {"project": str(face.dir), "tracer": tracer(),
            "pages": data.get("source", {}).get("pages", []),
            "lines_read": data.get("specimen_lines", []),
            "letters": "".join(have), "count": len(have),
            "missing_basic": "".join(c for c in want if c not in have),
            "fonts": sorted(str(p) for p in face.dist.glob("*.[ot]tf"))}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("add", help="bring an image into the project")
    p.add_argument("project"); p.add_argument("image")
    p.add_argument("--source", default="", help="where the image is from, as the person says it (recorded, not checked)")
    p.add_argument("--date", default="", help="when the source was made or published, if known")
    p.add_argument("--note", default="")
    p.add_argument("--crop", default="", help="x0,y0,x1,y1 in the image's pixels: keep only this part")
    p.add_argument("--scale", type=float, default=0.0, help="enlarge by this factor (default: chosen so the tallest line is about 400 px)")
    p.set_defaults(fn=cmd_add)

    p = sub.add_parser("survey", help="find lines and letter boxes on a page")
    p.add_argument("project"); p.add_argument("--page", type=int, default=1)
    p.add_argument("--min-line-height", type=int, default=100, help="ignore rows of ink shorter than this many px")
    p.add_argument("--min-letter-width", type=int, default=12)
    p.set_defaults(fn=cmd_survey)

    p = sub.add_parser("label", help="say what a band reads, one token per numbered box")
    p.add_argument("project"); p.add_argument("--page", type=int, default=1)
    p.add_argument("--band", type=int, required=True)
    p.add_argument("--text", required=True, help="a character per box; [fi] several touching letters in one box; ? unreadable; ~ not a letter. Spaces are free")
    p.add_argument("--line", required=True, help="a name for this size of lettering, e.g. main, small. Bands at one size share a name")
    p.add_argument("--by", default="agent", help="who read it: agent | human, or the agent's name (e.g. codex)")
    p.set_defaults(fn=cmd_label)

    p = sub.add_parser("unlabel", help="drop a band's letters so it can be read again")
    p.add_argument("project"); p.add_argument("--page", type=int, default=1); p.add_argument("--band", type=int, required=True)
    p.set_defaults(fn=cmd_unlabel)

    p = sub.add_parser("set", help="record a fact: family_name, designer, copyright, version, license.text, license.url, metrics.spacing.straight")
    p.add_argument("project"); p.add_argument("key"); p.add_argument("value")
    p.set_defaults(fn=cmd_set)

    p = sub.add_parser("build", help="cut, trace, space, compile and proof")
    p.add_argument("project"); p.add_argument("--stages", default="", help="comma-separated subset of cut,cast,sort,justify,matrix,proof")
    p.add_argument("--fresh", action="store_true", help="throw away traces, UFO and fonts first (loses hand edits to the UFO)")
    p.set_defaults(fn=cmd_build)

    p = sub.add_parser("status", help="what the project has so far")
    p.add_argument("project"); p.set_defaults(fn=cmd_status)

    a = ap.parse_args()
    try:
        print(json.dumps(a.fn(a), indent=2, default=str))
    except (RuntimeError, ValueError, FileNotFoundError, KeyError) as e:
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
