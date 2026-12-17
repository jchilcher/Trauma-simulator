"""Patient handling (spec 13 handling row, 10.8, 3.5): moving a patient disturbs clots,
displaces unstable fractures, can worsen an unstable spinal cord injury when it is done
without spinal motion restriction, and -- in severe hypothermia -- raises the risk of
ventricular fibrillation.

A move sets a transient ``handling`` level that pain, coagulation (clot dislodgement) and
rhythm (VF in severe hypothermia) already read; that level decays over the handling time
constant. The discrete mechanical consequences (fracture displacement and re-bleeding,
cord worsening) are rolled once per move with the patient's deterministic physiology RNG.

No I/O, no wall clock, no globals (spec 0).
"""
from __future__ import annotations

import math

from traumasim.core.enums import Fracture, Severity


def _smr(p) -> bool:
    return p.flags.get("smr", 0.0) > 0.5 or p.spinal_restricted


def move(p, w, move_type: str) -> None:
    """Apply one handling event of the given kind (drag, carry, roll, log_roll, sit_up...)."""
    from traumasim.core.apply import log_event
    ht = w.data.t("physiology/handling")
    moves = ht["moves"]
    base = moves.get(move_type, moves["default"])
    smr = _smr(p)
    intensity = base * ht["smr_reduction"] if smr else base
    if intensity > p.handling:
        p.handling = intensity
    rng = p.rng.physio
    # unstable long-bone fractures displace further and can shed their clot when moved
    # without a splint (a stable or splinted fracture rides through the move)
    fx = ht["fracture"]
    for sid in sorted(p.body.touched_ids):
        s = p.body.structures.get(sid)
        if s is None or s.kind != "bone" or getattr(s, "fracture", 0) < Fracture.SIMPLE:
            continue
        if s.stable or s.splinted:
            continue
        if rng.uniform() < fx["prob_per_intensity"] * intensity:
            s.displacement_mm += fx["displace_mm"] * intensity
            s.angulation_deg += fx["angulate_deg"] * intensity
            for b in p.bleeds:
                if b.source_structure == sid and b.clot_strength > 0.0:
                    b.clot_strength *= fx["clot_loss"]
                    b.dislodged += 1
            log_event(w, p.id, "handling", Severity.WARNING,
                      "%s displaces (%s without splint)" % (s.name, move_type))
    # an unstable spinal injury worsens when the patient is moved without motion restriction
    cd = ht["cord"]
    if not smr and p.flags.get("unstable_spine", 0.0) > 0.5:
        worst = None
        for sid in p.body.structures:
            s = p.body.structures[sid]
            if (s.kind == "spinal_segment" and getattr(s, "injury", 0) > 0
                    and s.cord_integrity > cd["floor"]):
                if worst is None or s.cord_integrity < worst.cord_integrity:
                    worst = s
        if worst is not None and rng.uniform() < cd["prob_per_intensity"] * intensity:
            from traumasim.injury.damage import damage_cord
            damage_cord(p, w.data, worst.id, cd["loss_per_intensity"] * intensity,
                        p.new_id(), "handling", w.t)
            log_event(w, p.id, "handling", Severity.WARNING,
                      "cord injury worsened (moved without motion restriction)")


def decay(p, w, dt: float) -> None:
    """Fade the transient handling level between moves."""
    if p.handling <= 0.0:
        return
    tau = w.data.t("physiology/handling")["decay_tau_s"]
    p.handling *= math.exp(-dt / tau)
    if p.handling < 1e-3:
        p.handling = 0.0
