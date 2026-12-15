"""Builds resolved structure definitions, hull and spatial index from anatomy tables."""
from __future__ import annotations

from traumasim.anatomy.geometry import capsule_from_list
from traumasim.anatomy.mirror import mirror_entry
from traumasim.anatomy.spatial import GridIndex


def index_structures(data) -> None:
    tab = data.tables["anatomy/structures"]
    defs: dict[str, dict] = {}
    order: list[str] = []
    grid = GridIndex()
    for raw in tab["structures"]:
        for e in mirror_entry(raw):
            e["capsules"] = [capsule_from_list(s) for s in e["shapes"]]
            defs[e["id"]] = e
            order.append(e["id"])
            for c in e["capsules"]:
                grid.add(e["id"], c)
    data.structure_defs = defs
    data.structure_order = order
    data.tables["_grid"] = {"grid": grid}
    hull = []
    if "anatomy/hull" in data.tables:
        for seg in data.tables["anatomy/hull"]["segments"]:
            h = dict(seg)
            h["capsules"] = [capsule_from_list(s) for s in seg["shapes"]]
            hull.append(h)
    data.hull = hull
    # children lists for vessel/nerve trees
    children: dict[str, list[str]] = {}
    for sid in order:
        par = defs[sid].get("parent", "")
        if par:
            children.setdefault(par, []).append(sid)
    data.tables["_tree"] = {"children": children}


def grid_of(data) -> GridIndex:
    return data.tables["_grid"]["grid"]
