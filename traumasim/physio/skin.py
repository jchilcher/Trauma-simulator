"""Per-region skin appearance (spec 11.5).

Each of the six thermal segments carries a SkinState whose perfusion, temperature,
cyanosis, pallor, mottling, flush, sweat/wetness, goosebumps and capillary refill are
derived from the thermal shell node, the cutaneous blood flow set by thermoregulation, the
regional circulation, blood oxygenation and haemoglobin, and shock severity. Discrete
descriptor codes (warm/cool/cold, dry/moist/diaphoretic, pink/pale/ashen/cyanotic/mottled/
flushed) are set for the log and display layers. No RNG, I/O, wall-clock or globals.
"""
from __future__ import annotations

from traumasim.physio.thermal import SEG_REGION, NSEG


def _c01(x: float) -> float:
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def step(p, w, dt: float) -> None:
    if not p.skin or not p.thermal.shell:
        return
    sd = w.data.t("physiology/skin")
    th = p.thermal
    b = p.blood
    cv = p.cv
    sao2 = p.resp.sao2
    hb = b.hb
    lactate = b.lactate
    _thd = w.data.t("physiology/thermal")
    sbf_max = _thd["sbf_max_frac"]
    sbf0 = _thd["sbf0_frac"]  # thermoneutral resting skin blood flow; the reference for "normal pink"
    piloerection = p.autonomic.piloerection
    cordf = p.neuro.cord_region if p.neuro.cord_region else None

    for i in range(NSEG):
        sk = p.skin[i]
        reg = SEG_REGION[i]
        # cutaneous perfusion: skin blood flow fraction, pulled down by regional flow loss
        perf = th.sbf[i] / sbf_max if sbf_max > 0.0 else th.sbf[i]
        if cv.flows and cv.q0 > 0.0:
            base_q = cv.q0 * w.data.circ.flow_frac[reg]
            if base_q > 0.0:
                rr = cv.flows[reg] / base_q
                if rr < 0.0:
                    rr = 0.0
                if rr < 1.0:
                    perf *= 0.4 + 0.6 * rr
        perf = _c01(perf)
        sk.perfusion = perf
        sk.temp_c = th.shell[i]
        # perfusion relative to the thermoneutral resting flow: 1.0 = normally pink, below 1 =
        # stagnant/vasoconstricted. Skin colour and capillary refill are judged against resting
        # flow, not the maximal (heat-vasodilated) flow that `perf` is a fraction of -- otherwise a
        # normal resting patient (sbf ~ sbf0) reads as pale and cyanotic.
        perf_rest = _c01(perf / sbf0) if sbf0 > 0.0 else perf

        # cyanosis: capillary deoxyhaemoglobin above threshold (masked by anaemia). The baseline a-v
        # extraction and the arterial saturation give the central component (shows everywhere); the
        # stasis component from sluggish flow is weighted to the extremities (acral/peripheral
        # cyanosis), so thermoneutral vasoconstriction at a normal SaO2 does not turn the trunk blue.
        extract = sd["extraction_at_rest"] + (
            sd["extraction_stasis_gain"] * (1.0 - perf_rest) * sd["cyanosis_stasis_region"][i])
        if extract > 0.9:
            extract = 0.9
        cap_sat = sao2 * (1.0 - extract)
        deoxy = hb * (1.0 - cap_sat)
        sk.cyanosis = _c01((deoxy - sd["cyanosis_deoxy_g_dl"]) / sd["cyanosis_scale_g_dl"])

        # pallor: vasoconstriction, worse when anaemic
        pallor = 1.0 - perf_rest
        if hb < sd["pallor_anemia_hb"]:
            pallor = pallor + (1.0 - pallor) * (sd["pallor_anemia_hb"] - hb) / sd["pallor_anemia_hb"]
        sk.pallor = _c01(pallor)

        # mottling: severe shock, knees (legs) first
        mot = (lactate - sd["mottle_lactate"]) / sd["mottle_scale"]
        sk.mottling = _c01(mot) * sd["mottle_gain"][i]

        # flush: cutaneous vasodilation (heat) or neurogenic loss of tone below a cord lesion
        flush = 0.0
        if perf > sd["flush_sbf_frac"]:
            flush = (perf - sd["flush_sbf_frac"]) / (1.0 - sd["flush_sbf_frac"])
        if th.shell[i] > sd["flush_warm_c"]:
            flush += (th.shell[i] - sd["flush_warm_c"]) * 0.1
        if cordf is not None:
            flush += (1.0 - cordf[reg]) * 0.5
        sk.flush = _c01(flush)

        sk.goosebumps = _c01(piloerection)

        # sweat and wetness
        sweat = th.sweat_g_min * w.data.t("physiology/thermal")["area_frac"][i]
        sk.sweat = sweat
        wet = 0.0
        for cov in p.clothing:
            if p.skin[i].region in cov.regions and cov.wet > wet:
                wet = cov.wet
        if w.environment.precipitation > wet:
            wet = w.environment.precipitation
        if sweat > sd["moist_g_min"]:
            sw = _c01(sweat / sd["diaphoretic_g_min"])
            if sw > wet:
                wet = sw
        sk.wetness = _c01(wet)

        # capillary refill time
        crt = sd["crt_base_s"] * (1.0 + sd["crt_perfusion_gain"] * (1.0 - perf_rest))
        if th.shell[i] < sd["crt_cold_c"]:
            crt *= 1.0 + sd["crt_cold_gain"] * (sd["crt_cold_c"] - th.shell[i])
        if crt > sd["crt_max_s"]:
            crt = sd["crt_max_s"]
        sk.crt_s = crt

        # discrete descriptors
        if sk.temp_c >= sd["warm_c"]:
            sk.temp_word = 0
        elif sk.temp_c >= sd["cool_c"]:
            sk.temp_word = 1
        else:
            sk.temp_word = 2
        if sweat >= sd["diaphoretic_g_min"]:
            sk.moisture = 2
        elif sk.wetness >= 0.3 or sweat >= sd["moist_g_min"]:
            sk.moisture = 1
        else:
            sk.moisture = 0
        if sk.cyanosis >= sd["color_cyanotic"]:
            sk.color = 3
        elif sk.mottling >= sd["color_mottled"]:
            sk.color = 4
        elif sk.flush >= sd["color_flushed"]:
            sk.color = 5
        elif sk.pallor >= sd["color_ashen"]:
            sk.color = 2
        elif sk.pallor >= sd["color_pale"]:
            sk.color = 1
        else:
            sk.color = 0
