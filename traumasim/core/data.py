"""Read-only container for loaded data tables (populated by the L3 loader)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class CircIndex:
    names: list[str] = field(default_factory=list)
    index: dict[str, int] = field(default_factory=dict)
    heart: int = 0
    pa: int = 1
    pv: int = 2
    aorta: int = 3
    svc: int = 4
    ivc_thor: int = 5
    ivc_abd: int = 6
    regions: list[str] = field(default_factory=list)
    region_index: dict[str, int] = field(default_factory=dict)
    bed: list[int] = field(default_factory=list)
    ven: list[int] = field(default_factory=list)
    drain: list[int] = field(default_factory=list)
    v0: list[float] = field(default_factory=list)
    c: list[float] = field(default_factory=list)
    thoracic: list[bool] = field(default_factory=list)
    frac: list[float] = field(default_factory=list)
    p_ref: list[float] = field(default_factory=list)
    v_ref: list[float] = field(default_factory=list)
    symp_r: list[float] = field(default_factory=list)
    symp_v: list[float] = field(default_factory=list)
    hydro: list[float] = field(default_factory=list)
    inlet: list[bool] = field(default_factory=list)
    flow_frac: list[float] = field(default_factory=list)
    ref_bv: float = 5000.0
    kind_of: list[int] = field(default_factory=list)
    region_of: list[int] = field(default_factory=list)
    limb_regions: dict[str, int] = field(default_factory=dict)


@dataclass(slots=True)
class Data:
    """All tables as plain dicts/lists. Treated as immutable after load."""
    tables: dict[str, dict] = field(default_factory=dict)
    circ: CircIndex = field(default_factory=CircIndex)
    structure_defs: dict[str, dict] = field(default_factory=dict)
    structure_order: list[str] = field(default_factory=list)
    hull: list[dict] = field(default_factory=list)
    version: str = ""

    def t(self, name: str) -> dict:
        return self.tables[name]
