"""Initial state of every subsystem for a freshly spawned patient."""
from __future__ import annotations

from traumasim.anatomy.graph import build_body
from traumasim.core.patient import BrainRegion, Eye, LimbState, Lung, Pleura, SkinState

N_BRAIN = 11
BRAIN_IDS = ["brain_cortex_L", "brain_cortex_R", "brain_subcortical_L", "brain_subcortical_R",
             "brain_diencephalon", "brain_midbrain", "brain_pons_upper", "brain_pons_lower",
             "brain_medulla", "brain_cerebellum_L", "brain_cerebellum_R"]
# thermal / skin body segments (spec 11.1): head, trunk and the four limbs
SEG_NAMES = ["head", "trunk", "arm_L", "arm_R", "leg_L", "leg_R"]
LIMB_NAMES = ["arm_L", "arm_R", "leg_L", "leg_R"]


def init_lists(p) -> None:
    n = p.neuro
    n.regions = [BrainRegion(BRAIN_IDS[i]) for i in range(N_BRAIN)]
    n.eyes = [Eye(), Eye()]
    n.hem_epidural = [0.0, 0.0, 0.0]
    n.hem_subdural = [0.0, 0.0, 0.0]
    n.hem_iph = [0.0, 0.0, 0.0]
    n.edema_ml = [0.0, 0.0, 0.0]
    n.icp_space = [10.0, 10.0, 10.0]
    n.hern = [0.0, 0.0, 0.0, 0.0, 0.0]
    n.limb_resp = [6, 6, 6, 6]
    n.limb_power = [1.0, 1.0, 1.0, 1.0]
    n.horner = [0.0, 0.0]
    r = p.resp
    r.lungs = [Lung(), Lung()]
    r.pleura = [Pleura(), Pleura()]
    p.limbs = [LimbState() for _ in range(4)]
    p.skin = [SkinState(region=SEG_NAMES[i]) for i in range(6)]


def init_subsystems(p, world, overrides: dict) -> None:
    p.body = build_body(world.data, p.demographics.height_m)
    init_lists(p)
    from traumasim.physio import baseline
    baseline.init_physiology(p, world, overrides)
