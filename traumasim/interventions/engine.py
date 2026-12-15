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
    if k == "pleural_vent":
        side = 1 if dev.sparams.get("side", "left") == "right" else 0
        pl = p.resp.pleura[side]
        pl.vent = True
        dev.outcome = "needle decompression %s" % dev.sparams.get("side", "left")
        return
    if k == "pleural_unvent":
        side = 1 if dev.sparams.get("side", "left") == "right" else 0
        p.resp.pleura[side].vent = False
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
    """Continuous effects of active devices: tourniquet cuff pressure and position."""
    cv = p.cv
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
