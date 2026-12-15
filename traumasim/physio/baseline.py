"""Resting-state initialization of all physiological subsystems."""
from __future__ import annotations


def init_physiology(p, world, overrides: dict) -> None:
    b = p.base
    p.blood.initial_ml = b.blood_volume_ml
    p.blood.rbc_ml = b.blood_volume_ml * b.hct
