"""Intervention engine (spec 13).

Definitions are data (data/interventions/*.json). treat() checks the target and
preconditions and creates a Device in progress. Time keeps running; progress() completes
devices when their duration has elapsed, rolls the success model on the intervention RNG
stream, and applies one-shot effects. apply_persistent() rebuilds the continuous effects
of active devices (tourniquet cuffs) every step. remove() applies removal effects.
"""
from __future__ import annotations

from traumasim.core.commands import OK, ERR_BAD_PARAMS, ERR_PRECONDITION
from traumasim.core.enums import ActionStatus, Severity
from traumasim.core.patient import Device, Infusion

LIMBS = ("arm_L", "arm_R", "leg_L", "leg_R")
LIMB_TOP_SEGMENT = {"arm_L": "upper_arm_L", "arm_R": "upper_arm_R", "leg_L": "thigh_L", "leg_R": "thigh_R"}


def definitions(w) -> dict:
    return w.data.t("interventions/kit")["interventions"]


def _log(w, p, sev: int, text: str) -> None:
    from traumasim.core.apply import log_event
    log_event(w, p.id, "treat", sev, text)


def has_access(p) -> bool:
    for d in p.devices:
        if d.kind in ("iv_access", "io_access") and d.status == ActionStatus.ACTIVE:
            return True
    return False


def access_site(p, w) -> str:
    for d in p.devices:
        if d.kind in ("iv_access", "io_access") and d.status == ActionStatus.ACTIVE:
            return d.target + "_ven"
    return "arm_L_ven"


def access_route(p) -> str:
    for d in p.devices:
        if d.kind == "iv_access" and d.status == ActionStatus.ACTIVE:
            return "iv"
    for d in p.devices:
        if d.kind == "io_access" and d.status == ActionStatus.ACTIVE:
            return "io"
    return ""


def active_tourniquet(p, limb: str):
    for d in p.devices:
        if d.kind == "tourniquet" and d.target == limb and d.status in (ActionStatus.ACTIVE, ActionStatus.IN_PROGRESS):
            return d
    return None


_ARM_REGIONS = ("upper_arm", "forearm", "hand", "arm", "elbow", "wrist", "shoulder", "clavicle")
_LEG_REGIONS = ("thigh", "leg", "lower_leg", "knee", "ankle", "foot", "hip")


def _limb_of(s) -> str:
    reg = s.region or ""
    side = s.side if s.side in ("L", "R") else ""
    if not side:
        return ""
    for r in _ARM_REGIONS:
        if r in reg:
            return "arm_" + side
    for r in _LEG_REGIONS:
        if r in reg:
            return "leg_" + side
    return ""


def bleeds_for(p, target: str) -> list:
    """Active, compressible external/soft-tissue bleeds matching a region, limb or wound id."""
    out = []
    wid = -1
    if target.lstrip("-").isdigit():
        wid = int(target)
    for b in p.bleeds:
        if not b.active or b.compressibility == "no":
            continue
        if b.limb == target or b.region == target or (wid >= 0 and b.wound_id == wid):
            out.append(b)
    return out


def _check_pre(p, w, pre: str, target: str) -> bool:
    if pre == "vascular_access":
        return has_access(p)
    if pre == "arm_target":
        return target.startswith("arm_")
    if pre == "tourniquet_on_limb":
        d = active_tourniquet(p, target)
        return d is not None and d.status == ActionStatus.ACTIVE
    return True


def treat(w, p, params: dict) -> tuple[int, str]:
    action = str(params.get("action", ""))
    defs = definitions(w)
    if action not in defs:
        return ERR_BAD_PARAMS, "unknown intervention '%s'" % action
    d = defs[action]
    target = str(params.get("target", ""))
    if d["target"] == "limb" and target not in LIMBS:
        return ERR_BAD_PARAMS, "%s needs a limb target (arm_L, arm_R, leg_L, leg_R)" % d["name"]
    if d["target"] == "patient":
        target = "patient"
    for pre in d.get("preconditions", []):
        if not _check_pre(p, w, pre, target):
            return ERR_PRECONDITION, "%s: precondition '%s' not met" % (d["name"], pre)
    opts = d.get("options", {})
    for k in opts:
        if k in params and str(params[k]) not in opts[k]:
            return ERR_BAD_PARAMS, "%s: %s must be one of %s" % (d["name"], k, ", ".join(opts[k]))
    if action == "tourniquet" and active_tourniquet(p, target) is not None and not params.get("second", False):
        return ERR_PRECONDITION, "a tourniquet is already on %s" % target
    dev = Device()
    dev.id = p.new_id()
    dev.kind = action
    dev.target = target
    dev.status = ActionStatus.IN_PROGRESS
    dev.t_start = w.t
    lo, hi = d["duration_s"]
    dur = params.get("duration_s")
    if dur is None:
        dur = lo + (hi - lo) * p.rng.intervention.uniform()
    dev.t_done = w.t + float(dur)
    for k in params:
        v = params[k]
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            dev.params[k] = float(v)
        elif isinstance(v, str):
            dev.sparams[k] = v
        elif isinstance(v, bool):
            dev.params[k] = 1.0 if v else 0.0
    for k in opts:
        if k not in dev.sparams:
            dev.sparams[k] = opts[k][0]
    p.devices.append(dev)
    w.touched_t[p.id] = w.t
    _log(w, p, Severity.INFO, "%s started (%s)" % (d["name"], target))
    if dev.t_done <= w.t:
        _complete(p, w, dev, d)
    return OK, "%s started" % d["name"]


def _success(p, w, dev: Device, d: dict) -> bool:
    sm = d.get("success_model", {"kind": "always"})
    if sm.get("kind", "always") == "always":
        return True
    pr = sm.get("p", 1.0)
    if isinstance(pr, dict):
        key = "arm" if dev.target.startswith("arm") else "leg"
        pr = pr.get(key, 1.0)
    if "shock_penalty" in sm and p.cv.sbp < 90.0:
        pr -= sm["shock_penalty"] * (90.0 - p.cv.sbp) / 50.0
    if "cold_penalty" in sm and p.thermal.blood_c < 35.0:
        pr -= sm["cold_penalty"]
    if "airway_difficulty_penalty" in sm:
        pr -= sm["airway_difficulty_penalty"] * p.traits.airway_difficulty
    forced = dev.params.get("force_success", -1.0)
    if forced >= 0.0:
        return forced > 0.5
    return p.rng.intervention.uniform() < pr


def _complete(p, w, dev: Device, d: dict) -> None:
    ok = _success(p, w, dev, d)
    sm = d.get("success_model", {})
    for e in d.get("effects", []):
        apply_effect(p, w, dev, e, ok, sm)
    if dev.status == ActionStatus.IN_PROGRESS:
        dev.status = ActionStatus.ACTIVE if ok else ActionStatus.FAILED
    if dev.outcome == "":
        dev.outcome = "success" if ok else "failed"
    _log(w, p, Severity.INFO if ok else Severity.NOTICE,
         "%s %s (%s)" % (d["name"], "done" if ok else "FAILED", dev.outcome))


def progress(p, w, dt: float) -> None:
    if not p.devices:
        return
    defs = definitions(w)
    for dev in p.devices:
        if dev.status == ActionStatus.IN_PROGRESS and w.t >= dev.t_done:
            _complete(p, w, dev, defs[dev.kind])


def limb_top_y(w, limb: str) -> float:
    seg = LIMB_TOP_SEGMENT[limb]
    for s in w.data.hull:
        if s["id"] == seg:
            top = -1.0
            for c in s["capsules"]:
                if c.ay > top:
                    top = c.ay
                if c.by > top:
                    top = c.by
            return top
    return 1.0


def apply_effect(p, w, dev: Device, e: dict, ok: bool, sm: dict) -> None:
    k = e["kind"]
    if k == "tourniquet":
        tight = dev.sparams.get("tightness", "occlusive")
        if not ok:
            tight = sm.get("fail_tightness", "partial")
            dev.outcome = "applied %s (not tight enough)" % tight
            ok = True
            dev.status = ActionStatus.ACTIVE
        else:
            dev.outcome = "applied " + tight
        dev.sparams["tightness_actual"] = tight
        dev.params["cuff_mmhg"] = e["cuff_mmhg"][tight]
        place = dev.sparams.get("placement", "high_and_tight")
        top = limb_top_y(w, dev.target)
        if place == "wound":
            ymax = -1.0
            for b in p.bleeds:
                if b.limb == dev.target and b.active and b.pos_y > ymax:
                    ymax = b.pos_y
            y = ymax + e["above_wound_m"] if ymax > 0.0 else top - e["high_tight_below_top_m"]
            if y > top - 0.02:
                y = top - 0.02
        else:
            y = top - e["high_tight_below_top_m"]
        dev.params["y"] = y
        return
    if k == "tourniquet_adjust":
        tq = active_tourniquet(p, dev.target)
        if tq is None:
            dev.outcome = "no tourniquet"
            return
        tight = dev.sparams.get("tightness", "occlusive")
        if not ok:
            tight = sm.get("fail_tightness", "partial")
        cuffs = definitions(w)["tourniquet"]["effects"][0]["cuff_mmhg"]
        tq.params["cuff_mmhg"] = cuffs[tight]
        tq.sparams["tightness_actual"] = tight
        dev.status = ActionStatus.DONE
        dev.outcome = "now " + tight
        return
    if k == "vascular_access":
        if ok:
            dev.outcome = "%s access in %s" % (e["route"].upper(), dev.target)
        else:
            dev.outcome = "missed"
        return
    if k == "infusion":
        fluid = dev.sparams.get("fluid", "ns")
        prod = w.data.t("circulation/blood")["products"][fluid]
        vol = dev.params.get("volume_ml", prod["unit_ml"])
        mode = dev.sparams.get("mode", "gravity")
        rt = w.data.t("circulation/blood")["rates_ml_min"]
        route = access_route(p)
        key = ("io_" if route == "io" else "iv_") + ("pressure" if mode == "pressure" else "gravity")
        rate = dev.params.get("rate_ml_min", rt[key])
        inf = Infusion()
        inf.id = dev.id
        inf.fluid = fluid
        inf.remaining_ml = vol
        inf.rate_ml_s = rate / 60.0
        warmed = p.flags.get("fluid_warmer", 0.0) > 0.5
        inf.warmed = warmed
        inf.temp_c = w.data.t("circulation/blood")["warmer_temp_c"] if warmed else prod["temp_c"]
        inf.route = route
        inf.site = access_site(p, w)
        inf.t_start = w.t
        p.infusions.append(inf)
        dev.status = ActionStatus.DONE
        dev.outcome = "%s %.0f mL at %.0f mL/min" % (prod["name"], vol, rate)
        return
    if k == "flag":
        if ok:
            p.flags[e["flag"]] = e["value"]
        return
    if k == "dry_clothing":
        for cov in p.clothing:
            cov.wet = 0.0
        dev.outcome = "wet clothing removed/dried"
        return
    if k == "add_covering":
        from traumasim.core.patient import Covering
        cov = Covering()
        cov.id = e.get("id", dev.kind)
        cov.regions = list(e["regions"])
        cov.clo = e.get("clo", 0.5)
        cov.kind = e.get("covering_kind", "clothing")
        cov.vapor_barrier = bool(e.get("vapor_barrier", False))
        cov.heat_w = e.get("heat_w", 0.0)
        if cov.heat_w > 0.0:
            cov.heat_until_t = w.t + e.get("duration_s", 3600.0)
        p.clothing.append(cov)
        dev.outcome = "applied " + cov.id
        return
    if k == "wound_packing":
        bs = bleeds_for(p, dev.target)
        hemo = dev.sparams.get("packing", "plain") == "hemostatic"
        for b in bs:
            b.packing = 1.0
            if hemo:
                b.hemostatic_agent = 1.0
        dev.outcome = "%s packed (%d site%s)" % (
            "hemostatic" if hemo else "plain", len(bs), "" if len(bs) == 1 else "s")
        if not bs:
            dev.outcome = "no compressible bleeding at " + dev.target
        return
    if k == "bleed_pressure":
        # continuous: re-applied every step by apply_persistent while the device is active
        dev.params["pressure"] = e.get("pressure", 1.0)
        dev.outcome = e.get("label", "pressure applied")
        return
    if k == "pelvic_binder":
        p.flags["pelvic_binder"] = 1.0
        for b in bleeds_for(p, "pelvic"):
            b.applied_pressure = max(b.applied_pressure, 0.6)
        dev.outcome = "pelvic binder applied"
        return
    if k == "airway_maneuver":
        # held open continuously by apply_persistent; store the level the device achieves
        dev.params["open"] = e.get("open", 1.0)
        dev.outcome = e.get("label", "airway opened")
        return
    if k == "airway_adjunct":
        r = p.resp
        kind = e.get("adjunct", "opa")
        dev.params["open"] = e.get("open", 1.0)
        r.adjunct = kind
        # an oral airway in a patient with an intact gag reflex provokes gagging and vomiting
        if kind == "opa" and r.reflexes > e.get("gag_reflex_thresh", 0.5):
            r.obs_vomit = min(1.0, r.obs_vomit + e.get("gag_vomit_obs", 0.5))
            r.adjunct = ""
            dev.status = ActionStatus.FAILED
            dev.outcome = "gagged on oral airway (reflexes intact)"
            from traumasim.core.apply import log_event
            from traumasim.core.enums import Severity
            log_event(w, p.id, "treat", Severity.NOTICE, "gagged and vomited on oral airway")
            return
        dev.outcome = kind.upper() + " placed"
        return
    if k == "airway_protect":
        r = p.resp
        adj = e.get("adjunct", "ett")
        surgical = bool(e.get("surgical", False))
        if ok or surgical:
            r.protected = True
            r.adjunct = adj
            r.tube_ok = True
            r.airway_maneuver = 1.0
            dev.outcome = {"ett": "intubated", "sga": "supraglottic airway in", "cric": "surgical airway"}.get(adj, "airway secured")
        else:
            # failed intubation attempt: tube in the esophagus, no ventilation
            r.protected = True
            r.adjunct = adj
            r.tube_ok = False
            dev.outcome = "misplaced tube (no ventilation)"
        return
    if k == "suction":
        r = p.resp
        r.obs_blood = 0.0
        r.obs_vomit = 0.0
        dev.outcome = "airway suctioned"
        return
    if k == "airway_remove":
        r = p.resp
        r.protected = False
        r.adjunct = ""
        r.airway_maneuver = 0.0
        return
    if k == "set_pose":
        from traumasim.core.enums import Pose
        p.pose = getattr(Pose, e.get("pose", "RECOVERY").upper(), p.pose)
        p.posture_placed = True
        dev.outcome = "repositioned (%s)" % e.get("pose", "recovery")
        return
    if k == "pleural_vent":
        side = 1 if dev.sparams.get("side", "left") == "right" else 0
        pl = p.resp.pleura[side]
        pl.vent = True
        dev.outcome = e.get("label", "needle decompression %s" % dev.sparams.get("side", "left"))
        return
    if k == "chest_seal":
        side = 1 if dev.sparams.get("side", "left") == "right" else 0
        pl = p.resp.pleura[side]
        vented = dev.sparams.get("type", "vented") == "vented"
        pl.seal = 1 if vented else 2
        pl.vent = vented
        dev.outcome = ("vented" if vented else "non-vented") + " chest seal %s" % dev.sparams.get("side", "left")
        return
    if k == "chest_tube":
        side = 1 if dev.sparams.get("side", "left") == "right" else 0
        pl = p.resp.pleura[side]
        pl.drain = 1
        pl.seal = 1
        pl.vent = True
        dev.outcome = "chest tube %s" % dev.sparams.get("side", "left")
        return
    if k == "oxygen":
        r = p.resp
        devs = w.data.t("physiology/respiration")["o2_devices"]
        name = dev.sparams.get("device", "non_rebreather")
        r.fio2 = devs.get(name, 0.85)
        r.o2_device = name
        dev.outcome = name.replace("_", " ") + " (FiO2 %.0f%%)" % (r.fio2 * 100.0)
        return
    if k == "oxygen_off":
        p.resp.fio2 = 0.21
        p.resp.o2_device = ""
        return
    if k == "bvm":
        r = p.resp
        r.bvm_rate = dev.params.get("rate", e.get("rate", 12.0))
        r.bvm_vt = dev.params.get("vt", e.get("vt", 500.0))
        dev.outcome = "BVM %.0f/min x %.0f mL" % (r.bvm_rate, r.bvm_vt)
        return
    if k == "bvm_off":
        p.resp.bvm_rate = 0.0
        return
    if k == "pleural_unvent":
        side = 1 if dev.sparams.get("side", "left") == "right" else 0
        p.resp.pleura[side].vent = False
        return
    if k == "cpr":
        # quality set continuously by apply_persistent from the rate/depth parameters
        dev.params.setdefault("rate", e.get("rate", 110.0))
        dev.params.setdefault("depth_cm", e.get("depth_cm", 5.0))
        dev.outcome = "CPR in progress"
        return
    if k == "defibrillate":
        from traumasim.physio.rhythm import set_rhythm
        from traumasim.physio import blood as _blood
        from traumasim.core.enums import Rhythm
        cv = p.cv
        cv.shocks += 1
        shockable = cv.rhythm in (Rhythm.VF, Rhythm.VT_PULSELESS)
        if not shockable:
            dev.outcome = "no shockable rhythm (no shock advised)"
            return
        if ok and cv.myocardial_injury < e.get("max_injury", 0.8) and _blood.volume(p) > e.get("min_volume_ml", 2000.0):
            set_rhythm(p, w, Rhythm.SINUS, "defibrillation: ROSC")
            dev.outcome = "shock delivered, ROSC"
        else:
            set_rhythm(p, w, Rhythm.ASYSTOLE if ok else cv.rhythm, "post-shock" if ok else "refractory to shock")
            dev.outcome = "shock delivered, no ROSC"
        return
    if k == "pericardiocentesis":
        cv = p.cv
        v = cv.space.get("pericardial", 0.0)
        drained = v * e.get("drain_frac", 0.85)
        cv.space["pericardial"] = v - drained
        dev.outcome = "pericardiocentesis drained %.0f mL" % drained
        return
    if k == "head_elevation":
        p.neuro.head_elevated = True
        dev.outcome = "head of bed elevated 30 degrees"
        return
    if k == "head_flat":
        p.neuro.head_elevated = False
        return
    if k == "cervical_collar":
        p.flags["c_collar"] = 1.0
        p.flags["smr"] = 1.0
        # a rigid collar impedes jugular venous drainage, nudging ICP up
        p.neuro.venous_obstruction = max(p.neuro.venous_obstruction, e.get("venous_obstruction", 0.3))
        for s in p.body.structures.values():
            if s.kind == "bone" and s.group.startswith("spine") and ("cerv" in s.id or s.id.startswith("C")):
                s.splinted = True
        dev.outcome = "cervical collar applied"
        return
    if k == "collar_loosen":
        p.neuro.venous_obstruction = 0.0
        dev.outcome = "collar loosened (venous drainage restored)"
        return
    if k == "spinal_motion_restriction":
        p.flags["smr"] = 1.0
        dev.outcome = "spinal motion restriction"
        return
    if k == "splint":
        n = 0
        for s in p.body.structures.values():
            if s.kind == "bone" and s.fracture > 0 and (s.region == dev.target or _limb_of(s) == dev.target):
                s.stable = True
                s.splinted = True
                n += 1
        p.flags["splinted_" + dev.target] = 1.0
        dev.params["pressure"] = e.get("pressure", 0.5)
        dev.outcome = "%s splinted (%d bone%s)" % (dev.target, n, "" if n == 1 else "s")
        return
    if k == "burn_dressing":
        p.flags["burn_dressed"] = 1.0
        dev.outcome = "burns dressed"
        return
    if k == "burn_cooling":
        # continuous relief while applied; set by apply_persistent, cleared on removal
        dev.params["relief"] = e.get("relief", 0.6)
        dev.outcome = "active cooling of the burn"
        return
    if k == "reperfusion":
        ci = w.data.circ
        i = ci.region_index.get(dev.target, -1)
        if i >= 0:
            mins = p.metabolic.ischemia_min[i] - dev.params.get("isch0", 0.0)
            if mins > 0.0:
                p.blood.k_load_meq += e["k_meq_per_min"] * mins
                p.blood.lactate_load_mmol += e["lactate_mmol_per_min"] * mins
        return


def apply_persistent(p, w) -> None:
    """Continuous effects of active devices: direct pressure/dressings on bleeds and
    tourniquet cuff pressure and position."""
    cv = p.cv
    # direct pressure and pressure dressings: re-asserted every step so they track new
    # bleeds and lift cleanly on removal. Packing and hemostatic agent persist on the site.
    if p.bleeds:
        for b in p.bleeds:
            b.applied_pressure = 0.0
        for dev in p.devices:
            if dev.status != ActionStatus.ACTIVE:
                continue
            if dev.kind in ("direct_pressure", "pressure_dressing", "junctional_tourniquet",
                            "splint", "traction_splint", "sling"):
                pr = dev.params.get("pressure", 1.0)
                for b in bleeds_for(p, dev.target):
                    if pr > b.applied_pressure:
                        b.applied_pressure = pr
            elif dev.kind == "pelvic_binder":
                for b in bleeds_for(p, "pelvic"):
                    if b.applied_pressure < 0.6:
                        b.applied_pressure = 0.6
    # manual airway maneuvers and basic adjuncts hold the tongue airway open while in place
    r = p.resp
    if not r.protected:
        open_max = 0.0
        for dev in p.devices:
            if dev.status == ActionStatus.ACTIVE and dev.kind in (
                    "head_tilt_chin_lift", "jaw_thrust", "opa", "npa"):
                o = dev.params.get("open", 1.0)
                if o > open_max:
                    open_max = o
        r.airway_maneuver = open_max
    # chest compressions: quality from how close rate and depth are to the targets
    cpr_dev = None
    for dev in p.devices:
        if dev.kind == "cpr" and dev.status == ActionStatus.ACTIVE:
            cpr_dev = dev
            break
    if cpr_dev is not None:
        cprp = w.data.t("circulation/cardio")["cpr"]
        rate = cpr_dev.params.get("rate", cprp["rate_ref"])
        depth = cpr_dev.params.get("depth_cm", cprp["depth_ref_cm"])
        rf = 1.0 - abs(rate - cprp["rate_ref"]) / cprp["rate_ref"]
        df = depth / cprp["depth_ref_cm"]
        if df > 1.0:
            df = 1.0
        q = rf * df
        if q < 0.0:
            q = 0.0
        if q > 1.0:
            q = 1.0
        cv.cpr_active = True
        cv.cpr_quality = q
        cv.cpr_rate = rate
    else:
        cv.cpr_active = False
        cv.cpr_rate = 0.0
    # active cooling gives continuous burn analgesia while applied
    cool = 0.0
    for dev in p.devices:
        if dev.kind == "burn_cooling" and dev.status == ActionStatus.ACTIVE:
            r = dev.params.get("relief", 0.6)
            if r > cool:
                cool = r
    if cool > 0.0:
        p.flags["burn_cooling"] = cool
    elif "burn_cooling" in p.flags:
        p.flags["burn_cooling"] = 0.0
    if not cv.cuff_p:
        return
    ci = w.data.circ
    for i in range(len(cv.cuff_p)):
        cv.cuff_p[i] = 0.0
    for dev in p.devices:
        if dev.kind == "tourniquet" and dev.status == ActionStatus.ACTIVE:
            i = ci.region_index.get(dev.target, -1)
            if i < 0:
                continue
            cuff = dev.params.get("cuff_mmhg", 0.0)
            if cuff > cv.cuff_p[i]:
                cv.cuff_p[i] = cuff
                cv.cuff_y[i] = dev.params.get("y", 0.0)
    # crush load acts as a circumferential cuff over the trapped limb
    if p.limbs:
        md = w.data.t("physiology/msk")
        contact = md["crush_contact_m2"]
        pa_to_mmhg = 1.0 / 133.322
        for li in range(4):
            lb = p.limbs[li]
            if not (lb.crushed and lb.crush_start_t >= 0.0 and w.t < lb.crush_end_t):
                continue
            i = ci.region_index.get(LIMBS[li], -1)
            if i < 0:
                continue
            cuff = lb.crush_kg * 9.81 / contact * pa_to_mmhg if contact > 0.0 else 0.0
            if cuff > cv.cuff_p[i]:
                cv.cuff_p[i] = cuff


def remove(w, p, params: dict) -> tuple[int, str]:
    did = int(params.get("device_id", -1))
    kind = str(params.get("kind", ""))
    target = str(params.get("target", ""))
    defs = definitions(w)
    for dev in p.devices:
        match = dev.id == did or (did < 0 and dev.kind == kind and (target == "" or dev.target == target))
        if match and dev.status in (ActionStatus.ACTIVE, ActionStatus.IN_PROGRESS):
            d = defs.get(dev.kind, {})
            for e in d.get("removal_effects", []):
                apply_effect(p, w, dev, e, True, {})
            dev.status = ActionStatus.REMOVED
            dev.removed_t = w.t
            if dev.kind in ("iv_access", "io_access"):
                p.infusions = []
            _log(w, p, Severity.INFO, "%s removed (%s)" % (d.get("name", dev.kind), dev.target))
            return OK, "removed"
    return ERR_PRECONDITION, "no matching device"
