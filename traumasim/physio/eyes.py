"""Eyes and pupils (spec 10.6).

Pupil diameter = mid-position + sympathetic dilation - parasympathetic constriction.
Constriction is driven by light (consensual: either optic nerve), a tonic component and
opioid miosis, carried by the Edinger-Westphal nucleus (midbrain) and CN III; pontine
lesions disinhibit it (pinpoint pupils). Dilation needs the hypothalamic-brainstem-cord
sympathetic pathway (lost in diencephalic, pontine and high cord lesions and in Horner
syndrome). With both pathways gone (midbrain lesion, death) the pupil rests mid-position
and fixed. Gaze state (deviation, palsies, roving, nystagmus, lids, reflexes) is stored
here; saccades and blinks are animated in L2.
"""
from __future__ import annotations

import math

from traumasim.core.enums import SeizureState


def _clamp01(x: float) -> float:
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def _ramp(x: float, a: float, b: float) -> float:
    if b <= a:
        return 1.0 if x >= b else 0.0
    return _clamp01((x - a) / (b - a))


def _conduction(p, sid: str) -> float:
    s = p.body.structures.get(sid)
    if s is None:
        return 1.0
    return s.conduction


def step(p, w, dt: float) -> None:
    et = w.data.t("physiology/eyes")
    n = p.neuro
    rg = n.regions
    eyes = n.eyes
    alive = p.status != 2
    lux = w.environment.light_lux
    if lux <= et["light_ref_lux"]:
        lightf = 0.0
    else:
        lightf = _clamp01(math.log10(lux / et["light_ref_lux"]) / math.log10(et["light_full_lux"] / et["light_ref_lux"]))
    cn2 = (_conduction(p, "cn2_L") * (1.0 - eyes[0].injured), _conduction(p, "cn2_R") * (1.0 - eyes[1].injured))
    aff = cn2[0] if cn2[0] > cn2[1] else cn2[1]
    mb = rg[5].function
    pons = rg[6].function if rg[6].function < rg[7].function else rg[7].function
    di = rg[4].function
    temp = p.thermal.blood_c
    hr = et["hypothermia_reflex"]
    tfac = _ramp(temp, hr[0], hr[1])
    fx = p.pharm.effects
    ew = mb * tfac if alive else 0.0
    para = et["tonic_constrict_mm"] + et["light_constrict_mm"] * lightf * aff
    para += et["opioid_constrict_mm"] * fx.get("miosis", 0.0)
    para *= 1.0 + et["pontine_disinhibition"] * (1.0 - pons) * mb
    au = p.autonomic
    s = au.stress
    sd = et["symp_dilate_mm_per_unit"] * (et["symp_dilate_floor"] + s - et["symp_rest"])
    if sd < 0.0:
        sd = 0.0
    cord = 0.0 if n.cord_level_complete <= et["cord_ciliospinal_index"] else 1.0
    spath = di * mb * pons * cord if alive else 0.0
    extra = et["drug_mydriasis_mm"] * fx.get("mydriasis", 0.0)
    gen = n.seizure == SeizureState.TONIC or n.seizure == SeizureState.CLONIC
    if gen:
        extra += et["seizure_dilate_mm"]
    a = 1.0 - math.exp(-dt / et["tau_s"])
    ar = n.arousal
    lat = et["latency_s"]
    # conjugate gaze deviation (positive = toward the patient's left)
    dl = rg[0].damage_irreversible + 0.5 * rg[0].compression
    dr = rg[1].damage_irreversible + 0.5 * rg[1].compression
    dev = et["hemisphere_deviation_deg"] * max(-1.0, min(1.0, (dl - dr) * 2.0))
    if (gen or n.seizure == SeizureState.FOCAL) and alive:
        dev += et["seizure_deviation_deg"] * (-1.0 if n.seizure_focus == 0 else 1.0)
    cn6 = 1.0 - _ramp(n.icp, et["cn6_icp"][0], et["cn6_icp"][1])
    bs = mb if mb < pons else pons
    rv = et["roving"]
    roving = alive and ar < rv["arousal_below"] and bs > rv["brainstem_above"] and not gen
    ny = et["nystagmus"]
    cb_l = 1.0 - rg[9].function
    cb_r = 1.0 - rg[10].function
    cb = cb_l if cb_l > cb_r else cb_r
    ny_amp = 0.0
    if cb > 0.3:
        ny_amp = ny["cerebellar_amp_deg"] * cb
    ny_amp += ny["drug_amp_deg"] * fx.get("nystagmus", 0.0)
    bob = alive and pons < ny["bobbing_pons_below"] and ar < 0.3 and rg[8].function > 0.2
    lid = et["lid"]
    lid_open = _ramp(ar, lid["closed_arousal"], lid["alert_arousal"]) if alive else 0.3
    bl = et["blink_hz"]
    if not alive or ar < lid["closed_arousal"]:
        blink = 0.0
    elif ar >= lid["alert_arousal"]:
        blink = bl["alert"]
    else:
        blink = bl["drowsy"]
    rc = et["raccoon"]
    swell = 0.0
    if p.flags.get("basilar_skull_fx", 0.0) > 0.5:
        th = (w.t - p.flags.get("basilar_skull_fx_t", w.t)) / 3600.0 - rc["onset_h"]
        if th > 0.0:
            swell = rc["max"] * (1.0 - math.exp(-th / rc["tau_h"]))
    cdn = et["cn3_down_out_deg"]
    corneal = alive and rg[6].function > et["corneal_pons_above"] and rg[7].function > et["corneal_pons_above"]
    occ = alive and bs > et["oculocephalic_above"]
    for i in (0, 1):
        e = eyes[i]
        side = "L" if i == 0 else "R"
        c3 = e.cn3 * _conduction(p, "cn3_" + side) * (1.0 - e.injured)
        hz = n.horner[i] if n.horner else 0.0
        target = (et["mid_mm"] + spath * (1.0 - et["horner_symp_loss"] * hz) * sd + extra
                  - c3 * ew * para)
        if target < et["min_mm"]:
            target = et["min_mm"]
        if target > et["max_mm"]:
            target = et["max_mm"]
        e.pupil_mm += (target - e.pupil_mm) * a
        refl = ew * c3 * aff
        e.light_reflex = _clamp01(refl)
        e.reflex_latency_s = lat[0] + (lat[1] - lat[0]) * (1.0 - e.light_reflex)
        other = cn2[1 - i]
        e.consensual = c3 > 0.3 and mb > 0.3 and other > 0.3 and alive
        palsy = 1.0 - c3
        outward = 1.0 if i == 0 else -1.0
        e.gaze_yaw_deg = dev + outward * cdn[0] * palsy
        e.gaze_pitch_deg = -cdn[1] * palsy
        e.abduction_limit = cn6 * _conduction(p, "cn6_" + side)
        e.adduction_limit = c3
        e.elevation_limit = c3
        e.depression_limit = c3 * _conduction(p, "cn4_" + side)
        e.ptosis = palsy if palsy > lid["ptosis_horner"] * hz else lid["ptosis_horner"] * hz
        e.periorbital_swelling = swell if swell > e.periorbital_swelling else e.periorbital_swelling
        e.swollen_shut = e.periorbital_swelling > et["swollen_shut_above"]
        ap = lid_open * (1.0 - 0.8 * e.ptosis)
        if e.swollen_shut:
            ap = 0.0
        e.lid_aperture = ap
        e.blink_rate = blink
        if roving:
            e.roving_amp_deg = rv["amp_deg"]
            e.roving_period_s = rv["period_s"]
        else:
            e.roving_amp_deg = 0.0
            e.roving_period_s = 0.0
        if bob:
            e.nystagmus_axis = 3
            e.nystagmus_amp_deg = 10.0
            e.nystagmus_freq_hz = 0.3
            e.nystagmus_fast_dir = -1
        elif ny_amp > 0.5 and alive:
            e.nystagmus_axis = 1
            e.nystagmus_amp_deg = ny_amp
            e.nystagmus_freq_hz = ny["freq_hz"]
            e.nystagmus_fast_dir = 1 if cb_l >= cb_r else -1
        else:
            e.nystagmus_axis = 0
            e.nystagmus_amp_deg = 0.0
            e.nystagmus_freq_hz = 0.0
            e.nystagmus_fast_dir = 0
        e.corneal_reflex = corneal
        e.oculocephalic_reflex = occ
    eyes[0].conjugate = abs(eyes[0].gaze_yaw_deg - eyes[1].gaze_yaw_deg) < 5.0 and cn6 > 0.7
    eyes[1].conjugate = eyes[0].conjugate
