"""Uniform-grid spatial index over capsules (rest pose, reference height)."""
from __future__ import annotations

from dataclasses import dataclass, field

from traumasim.anatomy.geometry import inside
from traumasim.anatomy.structures import Capsule


@dataclass(slots=True)
class GridIndex:
    cell: float = 0.04
    ox: float = -0.6
    oy: float = -0.05
    oz: float = -0.4
    nx: int = 30
    ny: int = 47
    nz: int = 20
    margin: float = 0.06
    caps: list[Capsule] = field(default_factory=list)
    owner: list[str] = field(default_factory=list)
    cells: dict[int, list[int]] = field(default_factory=dict)

    def key(self, ix: int, iy: int, iz: int) -> int:
        return (ix * self.ny + iy) * self.nz + iz

    def add(self, sid: str, c: Capsule) -> None:
        idx = len(self.caps)
        self.caps.append(c)
        self.owner.append(sid)
        m = c.r + self.margin
        x0 = int((min(c.ax, c.bx) - m - self.ox) / self.cell)
        x1 = int((max(c.ax, c.bx) + m - self.ox) / self.cell)
        y0 = int((min(c.ay, c.by) - m - self.oy) / self.cell)
        y1 = int((max(c.ay, c.by) + m - self.oy) / self.cell)
        z0 = int((min(c.az, c.bz) - m - self.oz) / self.cell)
        z1 = int((max(c.az, c.bz) + m - self.oz) / self.cell)
        for ix in range(max(0, x0), min(self.nx - 1, x1) + 1):
            for iy in range(max(0, y0), min(self.ny - 1, y1) + 1):
                for iz in range(max(0, z0), min(self.nz - 1, z1) + 1):
                    k = self.key(ix, iy, iz)
                    lst = self.cells.get(k)
                    if lst is None:
                        lst = []
                        self.cells[k] = lst
                    lst.append(idx)

    def candidates(self, x: float, y: float, z: float) -> list[int]:
        ix = int((x - self.ox) / self.cell)
        iy = int((y - self.oy) / self.cell)
        iz = int((z - self.oz) / self.cell)
        if ix < 0 or iy < 0 or iz < 0 or ix >= self.nx or iy >= self.ny or iz >= self.nz:
            return []
        return self.cells.get(self.key(ix, iy, iz), [])

    def query(self, x: float, y: float, z: float, extra: float) -> list[str]:
        """Structure ids whose capsule (radius + extra) contains the point; extra<=margin."""
        out: list[str] = []
        for i in self.candidates(x, y, z):
            if inside(x, y, z, self.caps[i], extra):
                sid = self.owner[i]
                if sid not in out:
                    out.append(sid)
        return out
