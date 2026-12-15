"""Initial state of every subsystem for a freshly spawned patient."""
from __future__ import annotations

from traumasim.anatomy.graph import build_body


def init_subsystems(p, world, overrides: dict) -> None:
    p.body = build_body(world.data, p.demographics.height_m)
