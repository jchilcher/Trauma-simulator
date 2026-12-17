"""Explicitly specified lesions (scenario/REPL input): reproducible injuries without
mechanism sampling, e.g. an epidural hematoma source or a tension pneumothorax."""
from __future__ import annotations

from traumasim.core.enums import Fracture
from traumasim.injury import damage as D


def lesion(p, data, params: dict, injury_id: int, t: float) -> tuple[int, list[str]]:
    typ = str(params.get("type", ""))
    side = str(params.get("side", "L"))
    si = 0 if side == "L" else 1
    sev = float(params.get("severity", 0.5))
    rng = p.rng.injury
    n = p.neuro
    if p.coag.first_injury_t < 0.0:
        p.coag.first_injury_t = t
    if typ == "epidural":
        D.damage_vessel(p, data, "middle_meningeal_" + side, float(params.get("lumen", 0.5)), False, injury_id, -1,
                        0.06 if side == "L" else -0.06, 1.66, False, "lesion", t)
        D.fracture_bone(p, data, "temporal_" + side, Fracture.SIMPLE, False, injury_id, -1, "lesion", t, rng)
        if "concussion" in params:
            n.concussion = max(n.concussion, float(params["concussion"]))
            n.loc_s = max(n.loc_s, float(params.get("loc_s", 60.0)))
            n.amnesia = True
        return 0, ["epidural hematoma source: middle meningeal artery %s laceration with temporal fracture" % side]
    if typ == "subdural":
        g = float(params.get("g", data.t("injury/bleeding")["bridging_vein_g"] * sev * 2.0))
        D.add_intracranial_source(p, data, "bridging_veins_" + side, "subdural", si, g, "venous", injury_id, t)
        return 0, ["acute subdural hematoma source %s (bridging veins)" % side]
    if typ == "dai":
        n.dai = max(n.dai, sev)
        n.tbi_severity = max(n.tbi_severity, sev)
        n.autoreg_impair = max(n.autoreg_impair, 0.6 * sev)
        for r in n.regions:
            r.edema_ml += float(params.get("edema_ml_per_region", 4.0)) * sev
        n.concussion = max(n.concussion, 1.0)
        n.loc_s = max(n.loc_s, 3600.0 * sev)
        return 0, ["diffuse axonal injury (severity %.2f)" % sev]
    if typ == "contusion":
        idx = 0 if side == "L" else 1
        D.damage_brain(p, data, idx, sev, injury_id, False, t)
        n.regions[idx].excitability = max(n.regions[idx].excitability, float(params.get("excitability", 0.8)))
        return 0, ["cortical contusion %s (severity %.2f)" % (side, sev)]
    if typ == "cord":
        lvl = str(params.get("level", "C5"))
        complete = bool(params.get("complete", True))
        msg = D.damage_cord(p, data, "cord_" + lvl, 1.0 if complete else sev, injury_id, "lesion", t)
        return 0, [msg]
    if typ == "pneumothorax":
        pl = p.resp.pleura[si]
        pl.leak_ml_per_breath = max(pl.leak_ml_per_breath, float(params.get("leak_ml_per_breath", 30.0)))
        pl.one_way = bool(params.get("tension", False))
        pl.air_ml += float(params.get("initial_ml", 0.0))
        return 0, ["%s pneumothorax %s" % ("tension" if pl.one_way else "simple", side)]
    if typ == "controlled_bleed":
        vol = float(params.get("volume_ml", 0.0))
        if "fraction" in params:
            vol = float(params["fraction"]) * p.blood.initial_ml
        rate = float(params.get("rate_ml_min", 100.0)) / 60.0
        if vol <= 0.0 or rate <= 0.0:
            return 2, ["controlled_bleed needs volume_ml or fraction, and rate_ml_min"]
        b = D.add_bleed(p, data, "arterial_line_" + str(injury_id), data.circ.aorta, "external", 0.0, "arterial",
                        "no", 1.0, injury_id, -1, "", 0.0, vol, 0.0, 1.0, t)
        b.fixed_rate = rate
        return 0, ["controlled hemorrhage %.0f mL at %.0f mL/min" % (vol, rate * 60.0)]
    if typ == "hemothorax":
        comp = data.circ.index["trunk_bed"]
        D.add_bleed(p, data, "intercostal_arteries_" + side, comp, "pleural_" + side,
                    float(params.get("g", 0.02)), "arterial", "no", 0.9, injury_id, -1, "chest", 1.3, 0.0, 0.2, 1.0, t)
        return 0, ["hemothorax source %s" % side]
    if typ == "tamponade":
        comp = data.circ.index["heart"]
        D.add_bleed(p, data, "heart", comp, "pericardial", float(params.get("g", 0.03)), "arterial", "no", 0.75,
                    injury_id, -1, "chest", 1.27, 0.0, 0.0, 1.0, t)
        return 0, ["cardiac wound bleeding into pericardium"]
    if typ == "vessel":
        sid = str(params.get("vessel", "superficial_femoral_artery_L"))
        if sid not in p.body.structures:
            return 2, ["unknown vessel"]
        sd = data.structure_defs[sid]
        c = sd["capsules"][0]
        lumen = float(params.get("lumen", 0.6))
        msg = D.damage_vessel(p, data, sid, lumen, bool(params.get("transected", False)), injury_id, -1,
                              c.ax, c.ay, bool(params.get("external", True)), "lesion", t)
        if bool(params.get("external", True)):
            reg = p.body.structures[sid].region
            w = D.new_wound(p, injury_id, c.ax, c.ay, c.az + 0.05, 0.0, 0.0, 1.0, reg, "laceration", 20.0, "lesion", t)
            for b in p.bleeds:
                if b.source_structure == sid:
                    b.wound_id = w.id
                    w.bleed_site_ids.append(b.id)
        return 0, [msg]
    if typ == "organ":
        sid = str(params.get("organ", "spleen"))
        msg = D.damage_organ(p, data, sid, sev, injury_id, -1, 0.0, 1.1, "lesion", t, rng, False)
        return 0, [msg or "no change"]
    if typ == "fracture":
        sid = str(params.get("bone", "femur_L"))
        kind = {"incomplete": 1, "simple": 2, "comminuted": 3}.get(str(params.get("kind", "simple")), 2)
        msg = D.fracture_bone(p, data, sid, kind, bool(params.get("open", False)), injury_id, -1, "lesion", t, rng)
        return 0, [msg or "no change"]
    if typ == "concussion":
        n.concussion = max(n.concussion, sev)
        n.loc_s = max(n.loc_s, float(params.get("loc_s", 60.0)))
        n.amnesia = True
        return 0, ["concussion"]
    if typ == "airway":
        p.resp.obs_foreign = max(p.resp.obs_foreign, sev)
        return 0, ["airway obstruction (foreign body %.0f%%)" % (sev * 100)]
    if typ == "commotio":
        p.flags["commotio_cordis"] = 1.0
        return 0, ["commotio cordis"]
    if typ == "hypoglycemia":
        target = float(params.get("glucose_mg", 35.0))
        p.base.glucose = target
        p.blood.glucose = target
        p.metabolic.glycogen = float(params.get("glycogen", 0.4))
        return 0, ["hypoglycemia (blood glucose set to %.0f mg/dL)" % target]
    return 2, ["unknown lesion type '%s'" % typ]
