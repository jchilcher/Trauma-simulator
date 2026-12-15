"""Capsule geometry helpers (rest-pose body frame, meters)."""
from __future__ import annotations

import math

from traumasim.anatomy.structures import Capsule


def seg_dist2(px: float, py: float, pz: float, c: Capsule) -> float:
    """Squared distance from a point to the capsule's core segment."""
    abx = c.bx - c.ax
    aby = c.by - c.ay
    abz = c.bz - c.az
    apx = px - c.ax
    apy = py - c.ay
    apz = pz - c.az
    L2 = abx * abx + aby * aby + abz * abz
    t = 0.0
    if L2 > 1e-12:
        t = (apx * abx + apy * aby + apz * abz) / L2
        if t < 0.0:
            t = 0.0
        elif t > 1.0:
            t = 1.0
    dx = apx - t * abx
    dy = apy - t * aby
    dz = apz - t * abz
    return dx * dx + dy * dy + dz * dz


def inside(px: float, py: float, pz: float, c: Capsule, extra: float) -> bool:
    r = c.r + extra
    return seg_dist2(px, py, pz, c) <= r * r


def closest_on_seg(px: float, py: float, pz: float, c: Capsule) -> tuple[float, float, float]:
    abx = c.bx - c.ax
    aby = c.by - c.ay
    abz = c.bz - c.az
    L2 = abx * abx + aby * aby + abz * abz
    t = 0.0
    if L2 > 1e-12:
        t = ((px - c.ax) * abx + (py - c.ay) * aby + (pz - c.az) * abz) / L2
        t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return (c.ax + t * abx, c.ay + t * aby, c.az + t * abz)


def surface_normal(px: float, py: float, pz: float, c: Capsule) -> tuple[float, float, float]:
    qx, qy, qz = closest_on_seg(px, py, pz, c)
    dx = px - qx
    dy = py - qy
    dz = pz - qz
    n = math.sqrt(dx * dx + dy * dy + dz * dz)
    if n < 1e-9:
        return (0.0, 0.0, 1.0)
    return (dx / n, dy / n, dz / n)


def normalize(x: float, y: float, z: float) -> tuple[float, float, float]:
    n = math.sqrt(x * x + y * y + z * z)
    if n < 1e-12:
        return (0.0, 0.0, -1.0)
    return (x / n, y / n, z / n)


def capsule_from_list(s: list) -> Capsule:
    return Capsule(float(s[0]), float(s[1]), float(s[2]), float(s[3]), float(s[4]), float(s[5]),
                   float(s[6]))
