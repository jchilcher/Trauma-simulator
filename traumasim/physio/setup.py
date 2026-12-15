"""Initial state of every subsystem for a freshly spawned patient."""
from __future__ import annotations

from traumasim.anatomy.graph import build_body
from traumasim.core.patient import BrainRegion, Eye, Lung, Pleura

N_BRAIN = 11
BRAIN_IDS = ["brain_cortex_L", "brain_cortex_R", "brain_subcortical_L", "brain_subcortical_R",
             "brain_diencephalon", "brain_midbrain", "brain_pons_upper", "brain_pons_lower",
             "brain_medulla", "brain_cerebellum_L", "brain_cerebellum_R"]


def init_lists(p) -> None:
    n = p.neuro
    n.regions = [BrainRegion(BRAIN_IDS[i]) for i in range(N_BRAIN)]
    n.eyes = [Eye(), Eye()]
    n.hem_epidural = [0.0, 0.0, 0.0]
    n.hem_subdural = [0.0, 0.0, 0.0]
    n.hem_iph = [0.0, 0.0, 0.0]
    n.hem_rate_art = [0.0, 0.0, 0.0]
    n.hem_rate_ven = [0.0, 0.0, 0.0]
    n.edema_ml = [0.0, 0.0, 0.0]
    n.icp_space = [10.0, 10.0, 10.0]
    n.hern = [0.0, 0.0, 0.0, 0.0, 0.0]
    n.limb_resp = [6, 6, 6, 6]
    n.limb_power = [1.0, 1.0, 1.0, 1.0]
    n.horner = [0.0, 0.0]
    r = p.resp
    r.lungs = [Lung(), Lung()]
    r.pleura = [Pleura(), Pleura()]


def init_subsystems(p, world, overrides: dict) -> None:
    p.body = build_body(world.data, p.demographics.height_m)
    init_lists(p)
    from traumasim.physio import baseline
    baseline.init_physiology(p, world, overrides)
