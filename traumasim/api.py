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
        # coerce to the declared field type so the initial state is canonical: a client passing
        # snapshot_interval_s=60 (int) must land identically to a restore, which round-trips the
        # field back as 60.0 (float). Otherwise the byte-exact state hash would differ after a
        # rewind even though nothing physical changed. Mirrors set_config/set_env in apply.py.
        cur = getattr(config, k, None)
        setattr(config, k, type(cur)(cfg[k]) if cur is not None and not isinstance(cur, bool) else cfg[k])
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
