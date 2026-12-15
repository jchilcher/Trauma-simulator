"""Spinal cord and peripheral nerves (spec 10.8).

Descending tracts must pass every segment above a level, so the conduction reaching
segment k is the minimum integrity of segments 0..k. From that profile come diaphragm
(C3-C5) and intercostal drive, cardiac (T1-T4) and general (T1-L2) sympathetic outflow,
sympathetic tone per vascular region, the motor pathway of each limb (with its peripheral
nerves) and the innervation of each thermal segment (shivering and sweating below a
lesion are lost). Recomputed only when an injury changes cord or nerve state.
"""
from __future__ import annotations


def _band_mean(cum: list, a: int, b: int) -> float:
    s = 0.0
    for k in range(a, b + 1):
        s += cum[k]
    return s / (b - a + 1)


def _cond(p, sid: str) -> float:
    s = p.body.structures.get(sid)
    if s is None:
        return 1.0
    return s.conduction


def update(p, w) -> None:
    n = p.neuro
    if not n.cord_dirty:
        return
    n.cord_dirty = False
    ct = w.data.t("physiology/cord")
    cum = [1.0] * 30
    run = 1.0
    for k in range(30):
        s = p.body.structures.get(CORD_IDS[k])
        if s is not None and s.cord_integrity < run:
            run = s.cord_integrity
        cum[k] = run
    n.cord_cum = cum
    ph = 0.0
    for e in ct["phrenic_weights"]:
        ph += e[1] * cum[int(e[0])]
    ph *= 0.5 * (_cond(p, "phrenic_L") + _cond(p, "phrenic_R"))
    n.cord_resp_phrenic = ph
    b = ct["intercostal_band"]
    n.cord_resp_intercostal = _band_mean(cum, b[0], b[1])
    b = ct["cardiac_band"]
    n.cord_cardiac = _band_mean(cum, b[0], b[1])
    b = ct["sympathetic_band"]
    n.cord_sympathetic = _band_mean(cum, b[0], b[1])
    ci = w.data.circ
    rb = ct["region_bands"]
    cr = [1.0] * len(ci.regions)
    for i in range(len(ci.regions)):
        bd = rb.get(ci.regions[i])
        if bd is not None:
            cr[i] = _band_mean(cum, bd[0], bd[1])
    n.cord_region = cr
    ln = ct["limb_nerves"]
    path = [1.0, 1.0, 1.0, 1.0]
    for li in range(4):
        bd = ct["limb_motor_band"][li]
        cp = _band_mean(cum, bd[0], bd[1])
        side = "L" if li in (0, 2) else "R"
        spec = ln["arm"] if li < 2 else ln["leg"]
        nf = 0.0
        ws = 0.0
        for e in spec["nerves"]:
            nf += e[1] * _cond(p, e[0] + "_" + side)
            ws += e[1]
        nf = nf / ws if ws > 0.0 else 1.0
        if spec["plexus"]:
            nf *= _cond(p, spec["plexus"] + "_" + side)
        path[li] = cp * nf
    n.limb_path = path
    lv = ct["thermal_segment_level"]
    seg = [1.0] * 6
    for s in range(6):
        seg[s] = cum[int(lv[s])]
    n.cord_seg = seg
    lvl = 99
    comp = 99
    anyl = 99
    for k in range(30):
        if anyl == 99 and cum[k] < 0.85:
            anyl = k
        if lvl == 99 and cum[k] < 0.2:
            lvl = k
        if comp == 99 and cum[k] < 0.1:
            comp = k
    n.sensory_level = lvl
    n.cord_level_complete = comp
    n.cord_level_any = anyl


def sensory(p, level_index: int) -> float:
    """Fraction of sensory input from a dermatome level that reaches the brain."""
    cum = p.neuro.cord_cum
    if not cum or level_index < 0:
        return 1.0
    if level_index > 29:
        level_index = 29
    return cum[level_index]


CORD_IDS = ["cord_C1", "cord_C2", "cord_C3", "cord_C4", "cord_C5", "cord_C6", "cord_C7", "cord_C8",
            "cord_T1", "cord_T2", "cord_T3", "cord_T4", "cord_T5", "cord_T6", "cord_T7", "cord_T8",
            "cord_T9", "cord_T10", "cord_T11", "cord_T12", "cord_L1", "cord_L2", "cord_L3", "cord_L4",
            "cord_L5", "cord_S1", "cord_S2", "cord_S3", "cord_S4", "cord_S5"]
