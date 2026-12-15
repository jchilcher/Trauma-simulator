"""Body graph construction from anatomy data (per patient, dynamic state only)."""
from __future__ import annotations

from traumasim.anatomy.structures import KIND_CLASSES
from traumasim.core.patient import BodyGraph

NEURO_KINDS = ("brain_region", "eye")

_STATIC_MAP = {"tissue_class": "tissue", "pain_weight": "pain", "perfusion_source": "perf"}


def build_body(data, height_m: float) -> BodyGraph:
    bg = BodyGraph()
    defs = data.structure_defs
    for sid in data.structure_order:
        d = defs[sid]
        kind = d["kind"]
        if kind in NEURO_KINDS:
            continue
        cls = KIND_CLASSES[kind]
        s = cls()
        s.id = sid
        s.name = d["name"]
        s.kind = kind
        s.side = d.get("side", "")
        s.region = d.get("region", "")
        s.shapes = d["capsules"]
        s.tissue_class = d.get("tissue", "soft")
        s.pain_weight = float(d.get("pain", 0.0))
        s.perfusion_source = d.get("perf", "")
        for f in cls.STATIC:
            if f in ("name", "kind", "side", "region", "shapes", "tissue_class", "pain_weight",
                     "perfusion_source"):
                continue
            if f in d:
                v = d[f]
                cur = getattr(s, f)
                if isinstance(cur, float):
                    v = float(v)
                elif isinstance(cur, int) and not isinstance(cur, bool):
                    v = int(v)
                elif isinstance(cur, list):
                    v = list(v)
                setattr(s, f, v)
        bg.structures[sid] = s
    return bg


def get(p, sid: str):
    return p.body.structures.get(sid)


def mark(p, s) -> None:
    """Flag a structure as changed (serialized, and scanned by pain and signs)."""
    if not s.touched:
        s.touched = True
        p.body.touched_ids.append(s.id)
