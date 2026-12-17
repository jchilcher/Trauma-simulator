"""Burn pathophysiology over time (spec 11.5, 12.4).

Burned skin drives three ongoing processes once the injury has been applied:
  * capillary leak proportional to the partial/full-thickness TBSA (flag read by fluids,
    which moves plasma into the interstitium and causes burn shock);
  * evaporative water loss from the exposed interstitium (the water barrier is gone),
    which removes body water and adds to hypovolaemia; the matching heat loss is taken by
    the thermal model;
  * progressive airway oedema after an inhalation injury, which narrows the airway over
    tens of minutes to hours.

No RNG, I/O, wall-clock or globals; runs in the slow group.
"""
from __future__ import annotations

import math

from traumasim.physio import blood as bloodmod


def step(p, w, dt: float) -> None:
    tbsa = p.flags.get("burn_tbsa", 0.0)
    inhal = p.flags.get("inhalation_injury", 0.0) > 0.5
    if tbsa <= 0.0 and not inhal:
        return
    bt = w.data.t("injury/burns")

    if tbsa > 0.0:
        # capillary leak target (fluids relaxes toward it with its own time constant)
        leak = bt["leak_per_tbsa"] * tbsa
        if leak > bt["leak_max"]:
            leak = bt["leak_max"]
        p.flags["burn_leak"] = leak
        # Plasma sequestered into burned tissue. Burned dermis develops a strongly negative
        # interstitial (imbibition) pressure as damaged collagen swells, which drives
        # oedema far harder than the leak alone; a lumped whole-body interstitium cannot
        # represent a pressure that exists only in the burned fraction, and the rising
        # plasma oncotic pressure of a drying patient would otherwise shut filtration off
        # entirely. The total shift and its time course are calibrated to Parkland
        # (front-loaded, roughly half delivered in the first eight hours).
        el = bt["edema_ml_per_kg_per_tbsa_pct"] * p.demographics.mass_kg * tbsa * 100.0
        tau = bt["edema_tau_s"]
        age = w.t - p.flags.get("burn_t", w.t)
        dvo = el / tau * math.exp(-age / tau) * dt
        if dvo > 0.0:
            bloodmod.add_volume(p, w.data.circ, -dvo, -1)
            p.fluids.interstitial_ml += dvo
            p.fluids.burn_edema_ml += dvo
        # evaporative water loss from the interstitium (mL over this step); a dry dressing
        # restores part of the lost water barrier
        ml_h = bt["evap_ml_h_per_tbsa_pct"] * tbsa * 100.0
        ml_h *= 1.0 - bt.get("dressing_evap_reduction", 0.6) * p.flags.get("burn_dressed", 0.0)
        dv = ml_h * dt / 3600.0
        f = p.fluids
        if dv > f.interstitial_ml - 1000.0:
            dv = f.interstitial_ml - 1000.0
        if dv > 0.0:
            f.interstitial_ml -= dv
            f.evap_total_ml += dv

    if inhal:
        t0 = p.flags.get("burn_t", w.t) + bt["airway_edema_delay_s"]
        if w.t >= t0:
            r = p.resp
            cap = bt["airway_edema_cap"]
            inc = bt["airway_edema_rate_per_h"] * dt / 3600.0
            if r.obs_edema < cap:
                r.obs_edema += inc
                if r.obs_edema > cap:
                    r.obs_edema = cap
