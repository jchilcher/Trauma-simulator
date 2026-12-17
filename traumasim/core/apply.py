"""Application of queued commands inside the core (status codes, no exceptions)."""
from __future__ import annotations

from traumasim.core.commands import Command, OK, ERR_UNKNOWN_PATIENT, ERR_DEAD
from traumasim.core.enums import Severity
from traumasim.core.events import Event


def log_event(w, pid: int, kind: str, sev: int, text: str) -> Event:
    return w.event_log.add(Event(w.t, pid, kind, sev, text))


def apply_command(w, cmd: Command) -> int:
    from traumasim.physio.init import create_patient
    t = cmd.type
    prm = cmd.params
    w.log_command(cmd)
    if t == "spawn":
        n = int(prm.get("n", 1))
        template = str(prm.get("template", "adult"))
        for i in range(n):
            pid = int(prm["id"]) if ("id" in prm and n == 1) else w.next_patient_id
            if pid in w.patients:
                pid = w.next_patient_id
            if pid >= w.next_patient_id:
                w.next_patient_id = pid + 1
            p = create_patient(w, pid, template, prm.get("demographics", {}))
            if "pose" in prm:
                # The spawn pose is an initial condition (how the casualty was
                # standing/lying when injured), not an operator placement, so it
                # does NOT lock out the autonomic collapse-on-syncope below.
                p.pose = int(prm["pose"])
            w.patients[pid] = p
            w.order.append(pid)
            w.order.sort()
            from traumasim.core.scheduler import schedule_patient
            schedule_patient(w, p, w.clock.tick)
            log_event(w, pid, "spawn", Severity.INFO,
                      "patient %d spawned (%s, %s, %d y, %.0f kg)" % (
                          pid, template, "M" if p.demographics.sex == 0 else "F",
                          int(p.demographics.age), p.demographics.mass_kg))
            if not w.focus_ids and w.config.default_focus > 0:
                w.focus_ids.append(pid)
        return OK
    if t == "despawn":
        if cmd.patient_id not in w.patients:
            return ERR_UNKNOWN_PATIENT
        del w.patients[cmd.patient_id]
        w.order.remove(cmd.patient_id)
        if cmd.patient_id in w.focus_ids:
            w.focus_ids.remove(cmd.patient_id)
        return OK
    if t == "focus":
        ids = prm.get("ids")
        if ids is None:
            ids = [cmd.patient_id]
        w.focus_ids = [int(i) for i in ids if int(i) in w.patients][: w.config.max_focus]
        return OK
    if t == "pin":
        p = w.patients.get(cmd.patient_id)
        if p is None:
            return ERR_UNKNOWN_PATIENT
        p.pinned = bool(prm.get("on", True))
        return OK
    if t == "set_env":
        env = w.environment
        for k in prm:
            if hasattr(env, k):
                cur = getattr(env, k)
                setattr(env, k, type(cur)(prm[k]))
        return OK
    if t == "time":
        if "speed" in prm:
            w.clock.speed = float(prm["speed"])
        return OK
    if t == "set_config":
        for k in prm:
            if hasattr(w.config, k):
                cur = getattr(w.config, k)
                setattr(w.config, k, type(cur)(prm[k]))
        return OK
    if t == "injure":
        p = w.patients.get(cmd.patient_id)
        if p is None:
            return ERR_UNKNOWN_PATIENT
        from traumasim.injury.apply import injure
        st, msgs = injure(w, p, prm)
        w.touched_t[p.id] = w.t
        at = str(prm.get("at", ""))  # aim-point name -> lets the UI link a log line to the body
        for m in msgs:
            ev = log_event(w, p.id, "injury", Severity.WARNING if st == OK else Severity.NOTICE, m)
            if at:
                ev.refs = [at]
        return st
    if t in ("treat", "give_drug", "remove_device"):
        p = w.patients.get(cmd.patient_id)
        if p is None:
            return ERR_UNKNOWN_PATIENT
        if p.status == 2:
            return ERR_DEAD
        if t == "treat":
            from traumasim.interventions.engine import treat
            st, msg = treat(w, p, prm)
        elif t == "give_drug":
            from traumasim.pharm.give import give_drug
            st, msg = give_drug(w, p, prm)
        else:
            from traumasim.interventions.engine import remove
            st, msg = remove(w, p, prm)
        w.touched_t[p.id] = w.t
        if st != OK:
            log_event(w, p.id, t, Severity.NOTICE, msg)
        return st
    if t == "set_pose":
        p = w.patients.get(cmd.patient_id)
        if p is None:
            return ERR_UNKNOWN_PATIENT
        p.pose = int(prm.get("pose", 0))
        p.posture_placed = True
        return OK
    if t == "move_patient":
        p = w.patients.get(cmd.patient_id)
        if p is None:
            return ERR_UNKNOWN_PATIENT
        if p.status == 2:
            return ERR_DEAD
        from traumasim.physio import handling
        move_type = str(prm.get("move", prm.get("type", "roll")))
        if "pose" in prm:
            p.pose = int(prm["pose"])
            p.posture_placed = True
        handling.move(p, w, move_type)
        w.touched_t[p.id] = w.t
        return OK
    if t == "assess":
        p = w.patients.get(cmd.patient_id)
        if p is None:
            return ERR_UNKNOWN_PATIENT
        from traumasim.signs import assess as assess_mod
        kind = str(prm.get("kind", prm.get("type", "vitals")))
        lines, hand, is_move = assess_mod.observe(p, w, kind, prm)
        if is_move:
            from traumasim.physio import handling
            handling.move(p, w, "log_roll")
        elif hand > 0.0 and p.handling < hand:
            p.handling = hand
        for line in lines:
            log_event(w, p.id, "assess", Severity.INFO, line)
        w.touched_t[p.id] = w.t
        return OK
    return OK


def _history_row(p) -> dict:
    cv = p.cv
    r = p.resp
    n = p.neuro
    b = p.blood
    blood_ml = 0.0
    for v in cv.vol:
        blood_ml += v
    bleed = 0.0
    for bl in p.bleeds:
        if bl.active and bl.rate_ml_s > 0.0:
            bleed += bl.rate_ml_s
    return {
        "hr": cv.hr, "sbp": cv.sbp, "dbp": cv.dbp, "map": cv.map,
        "spo2": r.spo2, "rr": r.rr, "etco2": r.etco2, "temp": p.thermal.core_c,
        "gcs": n.gcs_e + n.gcs_v + n.gcs_m, "icp": n.icp, "cpp": n.cpp, "co": cv.co,
        "lactate": b.lactate, "hb": b.hb, "ph": b.ph, "glucose": b.glucose,
        "bleed_ml_min": bleed * 60.0, "blood_ml": blood_ml, "pain": p.pain.perceived,
        "ica": b.ica, "k": b.k, "pao2": r.pao2, "paco2": r.paco2,
    }


def record_world_periodic(w) -> None:
    """Called at 1 Hz sim time (spec 17.6): record trend history for the patients the UI can chart,
    and periodic full-world snapshots for rewind.

    History and snapshots are transient (excluded from the state hash), so recording never perturbs
    the physics. The ``next_*_tick`` cursors, however, ARE serialized, and a snapshot must capture
    them already advanced past the current tick: otherwise restoring that snapshot and stepping
    forward would re-record this very second (a duplicate history sample and snapshot). So both
    cursors are bumped here, before the snapshot blob is built — the scheduler no longer touches
    ``next_history_tick``."""
    cfg = w.config
    step = max(1, int(1.0 / cfg.master_dt + 0.5))
    if cfg.history:
        record_all = cfg.history_all
        for pid in w.order:
            p = w.patients.get(pid)
            if p is None:
                continue
            if record_all or pid in w.focus_ids or p.pinned:
                w.history.record(pid, w.t, _history_row(p))
    w.next_history_tick = w.clock.tick + step
    if cfg.snapshots and w.clock.tick >= w.next_snapshot_tick:
        w.next_snapshot_tick = w.clock.tick + max(1, int(cfg.snapshot_interval_s / cfg.master_dt + 0.5))
        w.snapshots.add(w.t, w.snapshot())
