"""Dispatch of 'injure' commands to injury generators."""
from __future__ import annotations

from traumasim.injury import ballistics, blast, blunt, burns, environment, lesion

MECHANISMS = ("gsw", "stab", "fragment", "blast", "fall", "impact", "crush", "burn", "exposure", "lesion")


def injure(w, p, params: dict) -> tuple[int, list[str]]:
    mech = str(params.get("mechanism", ""))
    p.injury_count += 1
    iid = p.injury_count
    t = w.t
    if mech == "gsw":
        st, msgs = ballistics.gunshot(p, w.data, params, iid, t)
    elif mech == "stab":
        st, msgs = ballistics.stab(p, w.data, params, iid, t)
    elif mech == "fragment":
        key = str(params.get("fragment", "fragment_medium"))
        o = ballistics.resolve_aim(p, w.data, params.get("at", "chest_L"), params.get("dir"),
                                   params.get("origin"), p.rng.injury,
                                   ballistics._scatter_param(params))
        v = float(params.get("velocity_mps", w.data.t("injury/projectiles")["projectiles"][key]["velocity_mps"]))
        msgs = ballistics.fragment_hit(p, w.data, key, v, o[0], o[1], o[2], o[3], o[4], o[5], iid, t)
        st = 0
    elif mech == "blast":
        st, msgs = blast.blast(p, w.data, params, iid, t, w.environment.enclosed)
    elif mech == "fall":
        st, msgs = blunt.fall(p, w.data, params, iid, t)
    elif mech == "impact":
        st, msgs = blunt.impact(p, w.data, params, iid, t)
    elif mech == "crush":
        st, msgs = blunt.crush(p, w.data, params, iid, t)
    elif mech == "burn":
        st, msgs = burns.burn(p, w.data, params, iid, t)
    elif mech == "exposure":
        st, msgs = environment.exposure(w, p, params, iid, t)
    elif mech == "lesion":
        st, msgs = lesion.lesion(p, w.data, params, iid, t)
    else:
        p.injury_count -= 1
        return 2, ["unknown mechanism '%s'" % mech]
    return st, ["injury #%d (%s): " % (iid, mech) + m if i == 0 else "  " + m for i, m in enumerate(msgs)]
