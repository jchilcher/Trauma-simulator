"""Tier promotion/demotion (spec 6.2).

The canonical patient state (compartment volumes, blood, gas, neuro, ...) is shared across
all tiers, so a tier change moves no blood and changes no slow state. The only tier-local
state is the T0 pulsatile sub-state (cv.t0): it is seeded from the canonical mean when a
patient starts running the pulsatile model (init_pulsatile) and dropped when it stops
(fold_back). promote/demote mark the transition for hysteresis; they carry no volume.
"""
from __future__ import annotations

from traumasim.physio import cardio_t0


def promote(p, w) -> None:
    pass


def demote(p, w) -> None:
    pass


def init_pulsatile(p, w) -> None:
    cardio_t0.init_pulsatile(p, w)


def fold_back(p, w) -> None:
    cardio_t0.fold_back(p, w)
