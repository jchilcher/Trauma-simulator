"""Tier promotion/demotion."""
from __future__ import annotations


def promote(p, w) -> None:
    pass


def demote(p, w) -> None:
    pass


def init_pulsatile(p, w) -> None:
    p.cv.t0.active = True


def fold_back(p, w) -> None:
    p.cv.t0.active = False
