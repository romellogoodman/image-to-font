"""build — run a project through cut → cast → sort → justify → matrix → proof."""

from __future__ import annotations

import time

from .face import Face, tracer

STAGES = ["cut", "cast", "sort", "justify", "matrix", "proof"]


def build(face: Face, stages: list[str] | None = None) -> dict:
    if len(face.read_manifest()) == 0:
        raise RuntimeError("nothing is labeled yet: run survey, then label each line")
    t0 = time.time()
    ran = []
    for stage in stages or STAGES:
        if stage == "cut":
            from .cut import cut; cut(face)
        elif stage == "cast":
            from .cast import cast_glyph_tracer, cast_potrace
            cast_potrace(face)
            if tracer() == "glyph-tracer":
                cast_glyph_tracer(face)
        elif stage == "sort":
            from .sort import sort; sort(face)
        elif stage == "justify":
            from .justify import justify; justify(face)
        elif stage == "matrix":
            from .matrix import matrix; matrix(face, ["otf", "ttf"])
        elif stage == "proof":
            from .proof import proof; proof(face)
        else:
            raise ValueError(f"unknown stage {stage!r}; stages are {STAGES}")
        ran.append(stage)
    return {"project": face.name, "tracer": tracer(), "ran": ran, "seconds": round(time.time() - t0, 1)}
