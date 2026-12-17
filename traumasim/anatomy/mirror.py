"""Left/right mirroring of authored anatomy (author one side, mirror via `side`)."""
from __future__ import annotations


def _sub(v, side: str):
    if isinstance(v, str):
        return v.replace("{s}", side)
    if isinstance(v, list):
        return [_sub(x, side) for x in v]
    if isinstance(v, dict):
        return {k: _sub(v[k], side) for k in v}
    return v


def mirror_entry(d: dict) -> list[dict]:
    """Return 1 (mid/L/R) or 2 (both) resolved entries."""
    if d.get("side") != "both":
        e = _sub(d, "")
        e["shapes"] = [list(s) for s in d.get("shapes", [])]
        return [e]
    out = []
    for side in ("L", "R"):
        e = _sub(d, side)
        e["side"] = side
        if "{s}" not in d["id"]:
            e["id"] = d["id"] + "_" + side
        if "{s}" not in d.get("region", "") and d.get("kind") != "skin":
            e["region"] = d["region"] + "_" + side
        shapes = []
        for s in d.get("shapes", []):
            s2 = list(s)
            if side == "R":
                s2[0] = -s2[0]
                s2[3] = -s2[3]
            shapes.append(s2)
        e["shapes"] = shapes
        out.append(e)
    return out
