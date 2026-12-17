"""Multi-rate fixed-step scheduling, tier management and speed management (6.1-6.3)."""
from __future__ import annotations

from traumasim.core.enums import Tier
from traumasim.physio import step as physio_step
from traumasim.physio import tiers as physio_tiers

MODE_T0 = 0
MODE_T1 = 1
MODE_T2 = 2


def _ticks(w, dt: float) -> int:
    n = int(dt / w.clock.master_dt + 0.5)
    return n if n > 0 else 1


def t2_dt(w) -> float:
    cfg = w.config
    if cfg.headless:
        return cfg.headless_t2_dt
    dt = cfg.t2_dt
    sp = w.clock.speed
    if sp > cfg.t1_slow_speed:
        dt = cfg.t2_dt * sp / cfg.t1_slow_speed
        if dt > cfg.t2_dt_max:
            dt = cfg.t2_dt_max
    return dt


def effective_mode(w, p) -> int:
    if p.tier == Tier.T0:
        if (not w.config.headless) and w.clock.speed > w.config.demote_speed:
            return MODE_T1
        return MODE_T0
    if p.tier == Tier.T1:
        return MODE_T1
    return MODE_T2


def desired_tier(w, p) -> int:
    if p.id in w.focus_ids and w.config.t0_enabled:
        idx = w.focus_ids.index(p.id)
        if idx < w.config.max_focus:
            return Tier.T0
        return Tier.T1
    if p.id in w.focus_ids or p.pinned:
        return Tier.T1
    last = w.touched_t.get(p.id, -1e9)
    if w.t - last < 30.0:
        return Tier.T1
    return Tier.T2


def schedule_patient(w, p, tick: int) -> None:
    """Reset a patient's next-update ticks for its current mode, starting at tick."""
    mode = effective_mode(w, p)
    p.mode = mode
    if mode == MODE_T2:
        k = _ticks(w, t2_dt(w))
        off = p.stagger % k
        base = tick - (tick % k) + off
        if base < tick:
            base += k
        p.next_fast = base
        p.next_slow = base
        p.next_resp = base
        p.next_thermal = base
    else:
        p.next_fast = tick
        p.next_resp = tick
        p.next_slow = tick
        p.next_thermal = tick


def update_tiers(w, tick: int) -> None:
    for pid in w.order:
        p = w.patients[pid]
        want = desired_tier(w, p)
        if want == Tier.T0 and p.tier != Tier.T0 and (w.t - p.demoted_t) < w.config.promote_hysteresis_s:
            want = Tier.T1
        old_mode = p.mode
        if want != p.tier:
            if p.tier == Tier.T0:
                physio_tiers.demote(p, w)
                p.demoted_t = w.t
            p.tier = want
            if want == Tier.T0:
                physio_tiers.promote(p, w)
        mode = effective_mode(w, p)
        if mode != old_mode:
            if old_mode == MODE_T0:
                physio_tiers.fold_back(p, w)
            if mode == MODE_T0:
                physio_tiers.init_pulsatile(p, w)
            schedule_patient(w, p, tick)


def next_due(w, p) -> int:
    if p.mode == MODE_T2:
        return p.next_fast
    n = p.next_fast
    if p.next_resp < n:
        n = p.next_resp
    if p.next_slow < n:
        n = p.next_slow
    return n


def step_due(w, p, tick: int) -> None:
    md = w.clock.master_dt
    if p.mode == MODE_T2:
        if tick < p.next_fast:
            return
        k = _ticks(w, t2_dt(w))
        dt = k * md
        do_thermal = tick >= p.next_thermal
        kt = _ticks(w, w.config.t2_thermal_dt)
        if kt < k:
            kt = k
        dtt = (tick - p.next_thermal) * md + kt * md if do_thermal else 0.0
        if do_thermal:
            dtt = kt * md
            p.next_thermal = tick + kt
        physio_step.step_patient(p, w, MODE_T2, dt, True, dt, True, dt, do_thermal, dtt)
        p.next_fast = tick + k
        return
    if p.mode == MODE_T1:
        kf = _ticks(w, w.config.t1_fast_dt)
        if w.clock.speed > w.config.t1_slow_speed and not w.config.headless:
            kf = _ticks(w, w.config.t2_dt)
        ks = _ticks(w, w.config.slow_dt)
        do_fast = tick >= p.next_fast
        do_slow = tick >= p.next_slow
        if not (do_fast or do_slow):
            return
        physio_step.step_patient(p, w, MODE_T1, kf * md, do_fast, kf * md, do_slow, ks * md,
                                 do_slow, ks * md)
        if do_fast:
            p.next_fast = tick + kf
            p.next_resp = p.next_fast
        if do_slow:
            p.next_slow = tick + ks
        return
    # T0
    ks = _ticks(w, w.config.slow_dt)
    kr = w.config.t0_resp_ticks
    do_resp = tick >= p.next_resp
    do_slow = tick >= p.next_slow
    physio_step.step_patient(p, w, MODE_T0, md, do_resp, kr * md, do_slow, ks * md,
                             do_slow, ks * md)
    p.next_fast = tick + 1
    if do_resp:
        p.next_resp = tick + kr
    if do_slow:
        p.next_slow = tick + ks


def run_until_tick(w, target: int) -> None:
    from traumasim.core.apply import apply_command, record_world_periodic
    while True:
        nxt = target
        if w.pending:
            ct = int(w.pending[0].t / w.clock.master_dt + 1e-6)
            if ct < w.clock.tick:
                ct = w.clock.tick
            if ct < nxt:
                nxt = ct
        for pid in w.order:
            nd = next_due(w, w.patients[pid])
            if nd < nxt:
                nxt = nd
        if w.next_history_tick < nxt:
            nxt = w.next_history_tick
        if nxt >= target:
            break
        if nxt < w.clock.tick:
            nxt = w.clock.tick
        w.clock.tick = nxt
        tnow = nxt * w.clock.master_dt
        changed = False
        while w.pending and w.pending[0].t <= tnow + 1e-9:
            cmd = w.pending.pop(0)
            apply_command(w, cmd)
            changed = True
        if changed or nxt % 100 == 0:
            update_tiers(w, nxt)
        for pid in list(w.order):
            p = w.patients.get(pid)
            if p is None:
                continue
            if next_due(w, p) <= nxt:
                step_due(w, p, nxt)
                w.steps += 1
        if w.next_history_tick <= nxt:
            record_world_periodic(w)  # advances next_history_tick / next_snapshot_tick itself
    if target > w.clock.tick:
        w.clock.tick = target
