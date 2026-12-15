"""Environmental exposures as injury commands (spec 12.4): immersion, wetting, cold/heat."""
from __future__ import annotations

from traumasim.core.enums import Immersion


def exposure(w, p, params: dict, injury_id: int, t: float) -> tuple[int, list[str]]:
    kind = str(params.get("kind", "cold"))
    env = w.environment
    msgs = []
    if kind in ("immersion", "cold_water"):
        env.immersion = Immersion.FULL if params.get("depth", "full") == "full" else Immersion.PARTIAL
        env.water_c = float(params.get("water_c", env.water_c))
        p.thermal.immersed_s = 0.0
        for c in p.clothing:
            c.wet = 1.0
        msgs.append("immersed in %.0f C water" % env.water_c)
    elif kind == "wet":
        for c in p.clothing:
            c.wet = max(c.wet, float(params.get("wetness", 1.0)))
        msgs.append("clothing soaked")
    elif kind == "cold":
        env.ambient_c = float(params.get("ambient_c", 0.0))
        env.wind_mps = float(params.get("wind_mps", env.wind_mps))
        env.radiant_c = env.ambient_c
        msgs.append("cold exposure %.0f C, wind %.0f m/s" % (env.ambient_c, env.wind_mps))
    elif kind == "heat":
        env.ambient_c = float(params.get("ambient_c", 40.0))
        env.radiant_c = float(params.get("radiant_c", env.ambient_c + 10.0))
        env.humidity = float(params.get("humidity", env.humidity))
        msgs.append("heat exposure %.0f C" % env.ambient_c)
    elif kind == "exit_water":
        env.immersion = Immersion.NONE
        msgs.append("removed from water")
    else:
        return 2, ["unknown exposure kind"]
    return 0, msgs
