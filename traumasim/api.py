"""Public Python API (L3 convenience over the core World).

    from traumasim.api import new_world, cmd
    w = new_world(seed=1)
    w.submit(cmd("spawn", params={"template": "reference_male"}))
    w.advance(60.0)
"""
from __future__ import annotations

from traumasim.core.commands import Command
from traumasim.core.config import Config
from traumasim.core.world import World
from traumasim.io.datastore import load_data


def new_world(seed: int = 0, config: Config | None = None, data=None, **cfg) -> World:
    if config is None:
        config = Config()
    for k in cfg:
        setattr(config, k, cfg[k])
    if data is None:
        data = load_data()
    return World.create(seed, config, data)


def restore_world(blob: str, data=None) -> World:
    if data is None:
        data = load_data()
    return World.restore(blob, data)


def cmd(type: str, patient_id: int = -1, t: float = -1.0, params: dict | None = None,
        **kw) -> Command:
    p = dict(params or {})
    p.update(kw)
    return Command(t, type, patient_id, p)
