"""Body-graph structure classes. Static fields (from data) are listed in STATIC
and are not serialized; dynamic state is."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar


@dataclass(slots=True)
class Capsule:
    ax: float = 0.0
    ay: float = 0.0
    az: float = 0.0
    bx: float = 0.0
    by: float = 0.0
    bz: float = 0.0
    r: float = 0.01


@dataclass(slots=True)
class DamageRecord:
    t: float = 0.0
    injury_id: int = 0
    mechanism: str = ""
    amount: float = 0.0
    note: str = ""


STATIC_BASE = ("name", "kind", "side", "region", "shapes", "tissue_class", "pain_weight",
               "perfusion_source")


@dataclass(slots=True)
class Structure:
    STATIC: ClassVar[tuple] = STATIC_BASE
    id: str = ""
    name: str = ""
    kind: str = ""
    side: str = ""
    region: str = ""
    shapes: list[Capsule] = field(default_factory=list)
    tissue_class: str = "soft"
    pain_weight: float = 0.0
    perfusion_source: str = ""
    integrity: float = 1.0
    function: float = 1.0
    damage: list[DamageRecord] = field(default_factory=list)
    ischemia_dose: float = 0.0
    touched: bool = False


@dataclass(slots=True)
class Bone(Structure):
    STATIC: ClassVar[tuple] = STATIC_BASE + ("bleed_capacity_ml", "group")
    group: str = ""
    fracture: int = 0
    open: bool = False
    displacement_mm: float = 0.0
    angulation_deg: float = 0.0
    stable: bool = True
    bleed_capacity_ml: float = 0.0
    bled_ml: float = 0.0
    splinted: bool = False


@dataclass(slots=True)
class Joint(Structure):
    STATIC: ClassVar[tuple] = STATIC_BASE + ("range_min_deg", "range_max_deg")
    grade: int = 0
    dislocated: bool = False
    stability: float = 1.0
    range_min_deg: float = 0.0
    range_max_deg: float = 0.0


@dataclass(slots=True)
class Vessel(Structure):
    STATIC: ClassVar[tuple] = STATIC_BASE + ("vtype", "diameter_mm", "compartment_id",
                                             "compressible", "pressure_frac")
    vtype: str = "artery"
    diameter_mm: float = 1.0
    compartment_id: str = ""
    compressible: str = "yes"
    pressure_frac: float = 1.0
    lumen_damage: float = 0.0
    transected: bool = False
    occlusion: float = 0.0


@dataclass(slots=True)
class Nerve(Structure):
    STATIC: ClassVar[tuple] = STATIC_BASE + ("nerve_type", "motor_targets", "sensory_region",
                                             "autonomic", "limb")
    nerve_type: str = "peripheral"
    motor_targets: list[str] = field(default_factory=list)
    sensory_region: list[str] = field(default_factory=list)
    autonomic: bool = False
    limb: str = ""
    conduction: float = 1.0


@dataclass(slots=True)
class SpinalSegment(Structure):
    STATIC: ClassVar[tuple] = STATIC_BASE + ("level", "level_index")
    level: str = ""
    level_index: int = 0
    cord_integrity: float = 1.0
    injury: int = 0
    edema: float = 0.0


@dataclass(slots=True)
class Organ(Structure):
    STATIC: ClassVar[tuple] = STATIC_BASE + ("organ_type", "bleeds_into", "vulnerability")
    organ_type: str = ""
    bleeds_into: str = "peritoneal"
    vulnerability: float = 1.0
    injury_grade: int = 0


@dataclass(slots=True)
class MuscleCompartment(Structure):
    STATIC: ClassVar[tuple] = STATIC_BASE + ("limb", "volume_ml", "nerves")
    limb: str = ""
    volume_ml: float = 500.0
    nerves: list[str] = field(default_factory=list)
    pressure_mmhg: float = 8.0
    excess_volume_ml: float = 0.0
    necrosis: float = 0.0
    myoglobin_release: float = 0.0
    crush_dose: float = 0.0


@dataclass(slots=True)
class SkinRegion(Structure):
    STATIC: ClassVar[tuple] = STATIC_BASE + ("tbsa_frac", "thermal_segment", "circ_region",
                                             "cord_level_index")
    tbsa_frac: float = 0.01
    thermal_segment: int = 1
    circ_region: str = "trunk"
    cord_level_index: int = 0
    perfusion: float = 1.0
    temp_c: float = 33.0
    sweat: float = 0.0
    wetness: float = 0.0
    burn_depth: int = 0
    burn_frac: float = 0.0
    burn_omega: float = 0.0
    contusions: float = 0.0
    abrasion: float = 0.0
    cooled: float = 0.0


KIND_CLASSES = {
    "bone": Bone,
    "joint": Joint,
    "ligament": Joint,
    "vessel": Vessel,
    "nerve": Nerve,
    "spinal_segment": SpinalSegment,
    "organ": Organ,
    "muscle_compartment": MuscleCompartment,
    "skin": SkinRegion,
}
