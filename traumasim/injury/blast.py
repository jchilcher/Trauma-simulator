"""Blast injuries (spec 12.2): primary overpressure, secondary fragments, tertiary
displacement, quaternary flash burns."""
from __future__ import annotations

import math

from traumasim.core.enums import Pose
from traumasim.injury import ballistics as B
from traumasim.injury import blunt
from traumasim.injury import burns
from traumasim.injury.tracks import find_entry


def logistic(x: float, x50: float, spread: float) -> float:
    if spread <= 0.0:
        return 1.0 if x >= x50 else 0.0
    z = (x - x50) / spread
    if z > 40.0:
        return 1.0
    if z < -40.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


def incident_overpressure_kpa(tab: dict, z: float) -> float:
    kg = tab["kg"]
    num = kg["p_num"] * (1.0 + (z / kg["a"]) ** 2)
    den = math.sqrt((1.0 + (z / kg["b"]) ** 2) * (1.0 + (z / kg["c"]) ** 2) * (1.0 + (z / kg["d"]) ** 2))
    return kg["patm_kpa"] * num / den


def impulse_kpa_ms(tab: dict, z: float, w_kg: float) -> float:
    kg = tab["kg"]
    i_bar_ms = kg["i_num"] * math.sqrt(1.0 + (z / kg["i_a"]) ** 4) / (z * z * (1.0 + (z / kg["i_b"]) ** 3) ** (1.0 / 3.0))
    return i_bar_ms * 100.0 * w_kg ** (1.0 / 3.0)


def blast(p, data, params: dict, injury_id: int, t: float, enclosed_env: bool) -> tuple[int, list[str]]:
    tab = data.t("injury/blast")
    rng = p.rng.injury
    w_kg = float(params.get("kg", params.get("charge_kg", 1.0)))
    r = float(params.get("distance_m", params.get("at", 5.0)))
    if w_kg <= 0.0 or r <= 0.0:
        return 2, ["bad blast parameters"]
    direction = params.get("dir", [0.0, 0.0, -1.0])
    cover = bool(params.get("cover", False))
    enclosed = bool(params.get("enclosed", enclosed_env))
    cased = bool(params.get("cased", True))
    z = r / w_kg ** (1.0 / 3.0)
    p_inc = incident_overpressure_kpa(tab, z)
    imp = impulse_kpa_ms(tab, z, w_kg)
    mult = 1.0
    if enclosed:
        mult *= tab["reflection_enclosed"]
    elif bool(params.get("near_wall", False)):
        mult *= tab["reflection_near_wall"]
    if cover:
        mult *= tab["cover_pressure_mult"]
    if p.pose in (Pose.PRONE, Pose.SUPINE):
        mult *= tab["prone_pressure_mult"]
    pk = p_inc * mult
    imp *= mult
    msgs = ["blast %.1f kg at %.1f m: Z %.2f, peak overpressure %.0f kPa, impulse %.0f kPa*ms" % (w_kg, r, z, pk, imp)]
    # ---- primary
    n = p.neuro
    if rng.uniform() < logistic(pk, tab["tm"]["p50_kpa"], tab["tm"]["spread_kpa"]):
        n.tympanic_rupture = True
        msgs.append("tympanic membrane rupture")
    pl = logistic(pk, tab["lung"]["p50_kpa"], tab["lung"]["spread_kpa"])
    if rng.uniform() < pl:
        sev = min(1.0, 0.25 + (pk - tab["lung"]["p50_kpa"] * 0.6) * tab["lung"]["severity_per_kpa"])
        for lung in p.resp.lungs:
            lung.blast = min(1.0, lung.blast + sev)
            lung.contusion = min(1.0, lung.contusion + sev * 0.8)
        if rng.uniform() < 0.3 * sev:
            side = rng.randint(2)
            p.resp.pleura[side].leak_ml_per_breath = max(p.resp.pleura[side].leak_ml_per_breath, 20.0 * sev)
        p.flags["blast_lung"] = sev
        msgs.append("primary blast lung injury (severity %.2f)" % sev)
    if rng.uniform() < logistic(pk, tab["bowel"]["p50_kpa"], tab["bowel"]["spread_kpa"]):
        from traumasim.injury.damage import damage_organ
        m = damage_organ(p, data, "small_bowel", 0.3 + 0.4 * rng.uniform(), injury_id, -1, 0.0, 1.0, "blast", t, rng, False)
        if m:
            msgs.append("blast bowel injury")
    # Primary blast TBI is rolled, not applied to everyone the curve gives a tail for, and
    # not at all below a floor: the deterministic form gave a 10 kPa wave -- a firework at
    # ten metres -- a concussion and left the casualty confused with no other injury.
    pt = logistic(pk, tab["tbi"]["p50_kpa"], tab["tbi"]["spread_kpa"])
    if pk >= tab["tbi"]["min_kpa"] and rng.uniform() < pt:
        conc = tab["tbi"]["concussion_max"] * pt * rng.range(0.6, 1.0)
        n.concussion = max(n.concussion, conc)
        n.loc_s = max(n.loc_s, conc * 60.0)
        msgs.append("blast mild TBI component")
    if z < tab["amputation"]["z_max"] and rng.uniform() < logistic(pk, tab["amputation"]["p50_kpa"], tab["amputation"]["spread_kpa"]):
        limb = "leg_L" if rng.uniform() < 0.5 else "leg_R"
        from traumasim.injury.blunt import traumatic_amputation
        msgs.extend(traumatic_amputation(p, data, limb, injury_id, t, rng))
    # ---- secondary: fragments
    fr = tab["fragments"]
    nfrag_total = w_kg * (fr["per_kg"] if cased else fr["uncased_per_kg"])
    pose_name = ["supine", "prone", "recovery", "sitting", "standing"][p.pose]
    area = tab["exposed_area_m2"][pose_name]
    if cover:
        area *= tab["cover_fragment_mult"]
    lam = nfrag_total / (4.0 * math.pi * r * r) * area
    nh = rng.poisson(lam)
    if nh > fr["max_hits"]:
        nh = fr["max_hits"]
    keys = list(fr["mass_mix"].keys())
    probs = [fr["mass_mix"][k] for k in keys]
    dn = math.sqrt(direction[0] ** 2 + direction[1] ** 2 + direction[2] ** 2) or 1.0
    ddx, ddy, ddz = direction[0] / dn, direction[1] / dn, direction[2] / dn
    hits_done = 0
    for _ in range(nh):
        u = rng.uniform()
        acc = 0.0
        key = keys[-1]
        for i in range(len(keys)):
            acc += probs[i]
            if u < acc:
                key = keys[i]
                break
        v0 = data.t("injury/projectiles")["projectiles"][key]["velocity_mps"]
        v = v0 * math.exp(-r / fr["decay_m"][key])
        # random aim point across the exposed silhouette (approximate by hull sampling).
        # Resample when the point lands off the silhouette -- the jitter can throw it clear
        # of the body, and dropping those fragments silently delivered a quarter of the
        # hits the exposure model called for.
        ox = oy = oz = 0.0
        found = False
        for _ in range(fr["aim_tries"]):
            seg = data.hull[rng.randint(len(data.hull))]
            c = seg["capsules"][rng.randint(len(seg["capsules"]))]
            f = rng.uniform()
            tx = c.ax + (c.bx - c.ax) * f + rng.normal(0.0, c.r * 0.5)
            ty = c.ay + (c.by - c.ay) * f + rng.normal(0.0, c.r * 0.5)
            tz = c.az + (c.bz - c.az) * f + rng.normal(0.0, c.r * 0.5)
            ox, oy, oz = tx - ddx * 1.0, ty - ddy * 1.0, tz - ddz * 1.0
            if find_entry(data, ox, oy, oz, ddx, ddy, ddz, 2.0) >= 0.0:
                found = True
                break
        if not found:
            continue
        m = B.fragment_hit(p, data, key, v, ox, oy, oz, ddx, ddy, ddz, injury_id, t)
        hits_done += 1
        msgs.extend(m)
    if nh > 0:
        msgs.append("%d fragment hits (expected %.1f)" % (hits_done, lam))
    # ---- tertiary
    disp = tab["displacement"]
    if rng.uniform() < logistic(imp, disp["impulse50_kpa_ms"], disp["spread"]):
        e = imp * disp["impact_energy_per_kpa_ms"]
        msgs.append("thrown by blast wind")
        st, m2 = blunt.fall(p, data, {"height_m": max(0.5, e / (p.demographics.mass_kg * 9.81)),
                                      "surface": "dirt", "orientation": "side" if rng.uniform() < 0.5 else "back"},
                            injury_id, t)
        msgs.extend(m2)
    # ---- quaternary
    rf = tab["fireball_radius_per_kg13"] * w_kg ** (1.0 / 3.0)
    if r < 2.0 * rf:
        frac = 0.8 if r < rf else 0.4
        regs = ["face", "neck", "hand_L", "hand_R", "forearm_L", "forearm_R"]
        st, m3 = burns.burn(p, data, {"source": "flash", "regions": regs, "fraction": frac,
                                     "temp_c": tab["flash_burn_temp_c"], "duration_s": tab["flash_burn_s"]},
                            injury_id, t)
        msgs.extend(m3)
        if enclosed:
            p.flags["inhalation_injury"] = 1.0
    p.coag.tissue_injury = min(1.0, p.coag.tissue_injury + 0.1 * pl)
    p.flags["blast_peak_kpa"] = max(p.flags.get("blast_peak_kpa", 0.0), pk)
    return 0, msgs
