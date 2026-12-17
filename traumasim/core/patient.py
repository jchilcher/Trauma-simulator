"""Patient and subsystem state containers (all @dataclass(slots=True))."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar

from traumasim.anatomy.structures import Structure
from traumasim.core.explain import ExplainBuffer
from traumasim.core.rng import PatientRNG


@dataclass(slots=True)
class Demographics:
    age: float = 30.0
    sex: int = 0
    height_m: float = 1.75
    mass_kg: float = 70.0
    body_fat_frac: float = 0.18
    fitness: float = 0.5


@dataclass(slots=True)
class Traits:
    baro_gain: float = 1.0
    catechol_sens: float = 1.0
    pain_tolerance: float = 1.0
    seizure_threshold: float = 1.0
    shiver_gain: float = 1.0
    coag_reserve: float = 1.0
    hemorrhage_tolerance: float = 1.0
    autoreg_lower_mmhg: float = 60.0
    airway_difficulty: float = 0.3
    vasovagal: float = 0.2
    language_left: bool = True


@dataclass(slots=True)
class Baselines:
    blood_volume_ml: float = 5000.0
    hr: float = 70.0
    hb: float = 14.5
    hct: float = 0.43
    platelets: float = 250.0
    fibrinogen: float = 3.0
    bmr_w: float = 80.0
    vo2_ml_min: float = 250.0
    vco2_ml_min: float = 200.0
    frc_ml: float = 2400.0
    tlc_ml: float = 6500.0
    vt_ml: float = 500.0
    rr: float = 14.0
    dead_space_ml: float = 150.0
    map_set: float = 93.0
    sv_ml: float = 75.0
    co_ml_s: float = 87.5
    stressed_ml: float = 1300.0
    unstressed_ml: float = 3700.0
    ecf_l: float = 14.0
    bsa_m2: float = 1.85
    heat_capacity_j_k: float = 245000.0
    glucose: float = 90.0
    chest_wall_mm: float = 40.0
    max_hr: float = 190.0


@dataclass(slots=True)
class CardioT0:
    """Pulsatile sub-state (valid while tier == T0)."""
    active: bool = False
    v_ra: float = 0.0
    v_rv: float = 0.0
    v_la: float = 0.0
    v_lv: float = 0.0
    beat_phase: float = 0.0
    beat_period: float = 0.857
    t_in_beat: float = 0.0
    p_ao: float = 0.0
    p_lv: float = 0.0
    p_ra: float = 0.0
    p_pa: float = 0.0
    q_ao: float = 0.0
    av_open: bool = False
    acc_t: float = 0.0
    acc_pao: float = 0.0
    acc_pmax: float = 0.0
    acc_pmin: float = 1000.0
    acc_co: float = 0.0
    acc_pra: float = 0.0
    last_sbp: float = 120.0
    last_dbp: float = 80.0
    last_map: float = 93.0
    last_sv: float = 70.0
    last_co: float = 87.5
    last_cvp: float = 4.0
    beats: int = 0
    sbp_insp_min: float = 300.0
    sbp_exp_max: float = 0.0
    paradox_mmhg: float = 0.0
    paradox_win_t: float = 0.0
    resp_phase: float = 0.0
    pit_inst: float = -4.0
    sv_beat: float = 70.0
    beat_max: float = 120.0
    beat_min: float = 80.0


@dataclass(slots=True)
class Cardio:
    vol: list[float] = field(default_factory=list)
    hr: float = 70.0
    sv: float = 75.0
    co: float = 87.5
    map: float = 93.0
    sbp: float = 120.0
    dbp: float = 80.0
    cvp: float = 4.0
    lap: float = 7.0
    pmsf: float = 7.0
    svr: float = 1.0
    ppa: float = 14.0
    p_ext: float = 0.0
    p_peri: float = 0.0
    coronary_pp: float = 70.0
    flows: list[float] = field(default_factory=list)
    bed_p: list[float] = field(default_factory=list)
    ven_p: list[float] = field(default_factory=list)
    region_r: list[float] = field(default_factory=list)
    contractility: float = 1.0
    rhythm: int = 0
    rhythm_since: float = 0.0
    arrest_t: float = 0.0
    no_flow_s: float = 0.0
    myocardial_o2: float = 1.0
    myocardial_injury: float = 0.0
    cardiac_contusion: float = 0.0
    cpr_quality: float = 0.0
    cpr_active: bool = False
    cpr_rate: float = 0.0
    shocks: int = 0
    pulse_pressure: float = 40.0
    shock_index: float = 0.6
    resp_var: float = 0.0
    q: float = 92.0
    ppv: float = 8.0
    p: list[float] = field(default_factory=list)
    c: list[float] = field(default_factory=list)
    v0b: list[float] = field(default_factory=list)
    ra0: list[float] = field(default_factory=list)
    rv: list[float] = field(default_factory=list)
    rd: list[float] = field(default_factory=list)
    auto: list[float] = field(default_factory=list)
    art_p: list[float] = field(default_factory=list)
    q_out: list[float] = field(default_factory=list)
    cuff_p: list[float] = field(default_factory=list)
    cuff_y: list[float] = field(default_factory=list)
    r_svc: float = 0.005
    r_ivct: float = 0.005
    r_ivca: float = 0.02
    r_pa: float = 0.08
    r_pv: float = 0.01
    lv_a: float = 0.83
    rv_a: float = 0.6
    c_pp: float = 1.9
    q0: float = 92.0
    map0: float = 93.0
    pp0: float = 40.0
    rap0: float = 3.5
    sv0: float = 80.0
    hr0: float = 70.0
    esv_l: float = 50.0
    esv_r: float = 50.0
    edv_l: float = 125.0
    edv_r: float = 130.0
    v_heart_model: float = 290.0
    pumping: bool = True
    leak_rate: float = 0.0
    caval_mult: float = 1.0
    iap: float = 0.0
    pose_hydro_f: float = -1.0  # smoothed pose-hydrostatic fraction; -1 = seed from pose on first step
    rosc_map_est: float = 0.0
    arrhythmia_hazard: float = 0.0
    space: dict[str, float] = field(default_factory=dict)
    t0: CardioT0 = field(default_factory=CardioT0)


@dataclass(slots=True)
class Blood:
    rbc_ml: float = 2150.0
    platelet_amt: float = 0.0
    fib_amt: float = 0.0
    factor_amt: float = 0.0
    protein_g: float = 200.0
    ica: float = 1.2
    k: float = 4.0
    k_load_meq: float = 0.0
    lactate: float = 1.0
    hco3: float = 24.0
    glucose: float = 90.0
    citrate_mmol: float = 0.0
    dilution_fraction: float = 0.0
    hb: float = 14.5
    hct: float = 0.43
    platelets: float = 250.0
    fibrinogen: float = 3.0
    factor_activity: float = 1.0
    ph: float = 7.40
    base_deficit: float = 0.0
    myoglobin: float = 0.0
    insulin_effect: float = 0.0
    lost_external_ml: float = 0.0
    lost_internal_ml: float = 0.0
    infused_ml: float = 0.0
    infused_rbc_ml: float = 0.0
    refill_ml: float = 0.0
    urine_ml: float = 0.0
    initial_ml: float = 5000.0
    protein_g_dl: float = 7.0
    infused_crystalloid_ml: float = 0.0
    lactate_load_mmol: float = 0.0
    glucose_load_mg: float = 0.0
    sodium_load_meq: float = 0.0
    acid_other: float = 0.0
    ca_supp_mmol: float = 0.0


@dataclass(slots=True)
class FluidCompartments:
    interstitial_ml: float = 10500.0
    intracellular_ml: float = 28000.0
    leak: float = 0.0
    urine_ml_h: float = 70.0
    mannitol_osm: float = 0.0
    sodium_load: float = 0.0
    capillary_p: float = 17.0
    interstitial0_ml: float = 10500.0
    pi0: float = -2.0
    pi_plasma0: float = 25.0
    p_interstitial: float = -2.0
    plasma0_ml: float = 2850.0
    refill_ml_min: float = 0.0
    osmotic_shift_ml: float = 0.0
    urine_total_ml: float = 0.0
    evap_total_ml: float = 0.0
    burn_edema_ml: float = 0.0


@dataclass(slots=True)
class Infusion:
    id: int = 0
    fluid: str = "ns"
    remaining_ml: float = 0.0
    rate_ml_s: float = 0.0
    temp_c: float = 20.0
    warmed: bool = False
    route: str = "iv"
    site: str = "arm_L_ven"
    given_ml: float = 0.0
    t_start: float = 0.0


@dataclass(slots=True)
class Pleura:
    air_ml: float = 0.0
    blood_ml: float = 0.0
    leak_ml_per_breath: float = 0.0
    one_way: bool = False
    open_hole_mm2: float = 0.0
    seal: int = 0
    vent: bool = False
    drain: int = 0
    drain_out_ml: float = 0.0
    pressure: float = -5.0
    collapse: float = 0.0


@dataclass(slots=True)
class Lung:
    alveolar_ml: float = 1200.0
    compliance: float = 1.0
    shunt: float = 0.02
    contusion: float = 0.0
    atelectasis: float = 0.0
    aspiration: float = 0.0
    blast: float = 0.0
    excursion: float = 1.0
    breath_sounds: float = 1.0
    flail: bool = False
    rib_fx: int = 0


@dataclass(slots=True)
class Resp:
    patency: float = 1.0
    obs_tongue: float = 0.0
    obs_blood: float = 0.0
    obs_vomit: float = 0.0
    obs_edema: float = 0.0
    obs_hematoma: float = 0.0
    obs_trauma: float = 0.0
    obs_foreign: float = 0.0
    airway_maneuver: float = 0.0
    adjunct: str = ""
    protected: bool = False
    tube_ok: bool = True
    reflexes: float = 1.0
    sound: str = "none"
    lungs: list[Lung] = field(default_factory=list)
    pleura: list[Pleura] = field(default_factory=list)
    drive: float = 1.0
    ve_demand: float = 7000.0
    ve: float = 7000.0
    capacity: float = 1.0
    rr: float = 14.0
    vt: float = 500.0
    va: float = 4900.0
    dead_space: float = 150.0
    pattern: int = 0
    work: float = 1.0
    fatigue: float = 0.0
    fio2: float = 0.21
    o2_device: str = ""
    bvm_rate: float = 0.0
    bvm_vt: float = 0.0
    bvm_paw_mean: float = 0.0
    fao2: float = 0.145
    pao2_alv: float = 100.0
    pao2: float = 95.0
    paco2: float = 40.0
    sao2: float = 0.97
    spo2: float = 0.97
    spo2_quality: float = 1.0
    etco2: float = 38.0
    p_it: float = -4.0
    mediastinal_shift: float = 0.0
    tracheal_dev: float = 0.0
    shunt_total: float = 0.02
    aa_gradient: float = 8.0
    gasp_timer: float = 0.0
    cold_shock: float = 0.0
    apnea_s: float = 0.0
    pattern_phase: float = 0.0
    breath_phase: float = 0.0
    lung_vol_inst: float = 0.0
    p_pl_inst: float = -5.0
    co2_inst: float = 0.0
    vomit_pending: float = 0.0
    aspirated: bool = False


@dataclass(slots=True)
class Metabolic:
    vo2_demand: float = 250.0
    vo2: float = 250.0
    vco2: float = 200.0
    do2: float = 1000.0
    cao2: float = 19.5
    svo2: float = 0.75
    o2_debt: float = 0.0
    o2_deficit_rate: float = 0.0
    glycogen: float = 1.0
    heat_w: float = 80.0
    seizure_mult: float = 1.0
    agitation: float = 0.0
    hepatic_function: float = 1.0
    cao2_0: float = 19.5
    renal_function: float = 1.0
    region_o2: list[float] = field(default_factory=list)
    ischemia_min: list[float] = field(default_factory=list)
    lactate_prod: float = 1.0
    lactate_rate: float = 0.0
    vo2_uptake: float = 250.0
    cvo2: float = 15.0
    o2_deficit: float = 0.0


@dataclass(slots=True)
class BrainRegion:
    id: str = ""
    perfusion: float = 1.0
    o2_status: float = 1.0
    energy_reserve: float = 1.0
    dysfunction_reversible: float = 0.0
    damage_irreversible: float = 0.0
    edema_ml: float = 0.0
    compression: float = 0.0
    excitability: float = 0.0
    contusion: float = 0.0
    function: float = 1.0


@dataclass(slots=True)
class Eye:
    pupil_mm: float = 4.0
    light_reflex: float = 1.0
    reflex_latency_s: float = 0.25
    consensual: bool = True
    gaze_yaw_deg: float = 0.0
    gaze_pitch_deg: float = 0.0
    conjugate: bool = True
    abduction_limit: float = 1.0
    adduction_limit: float = 1.0
    elevation_limit: float = 1.0
    depression_limit: float = 1.0
    lid_aperture: float = 1.0
    ptosis: float = 0.0
    nystagmus_axis: int = 0
    nystagmus_amp_deg: float = 0.0
    nystagmus_freq_hz: float = 0.0
    nystagmus_fast_dir: int = 0
    roving_amp_deg: float = 0.0
    roving_period_s: float = 0.0
    blink_rate: float = 0.25
    corneal_reflex: bool = True
    oculocephalic_reflex: bool = True
    periorbital_swelling: float = 0.0
    subconjunctival_hemorrhage: float = 0.0
    injured: float = 0.0
    swollen_shut: bool = False
    cn3: float = 1.0


@dataclass(slots=True)
class Neuro:
    regions: list[BrainRegion] = field(default_factory=list)
    eyes: list[Eye] = field(default_factory=list)
    hem_epidural: list[float] = field(default_factory=list)
    hem_subdural: list[float] = field(default_factory=list)
    hem_iph: list[float] = field(default_factory=list)
    hem_sah: float = 0.0
    edema_ml: list[float] = field(default_factory=list)
    csf_displaced_ml: float = 0.0
    cbv_delta_ml: float = 0.0
    icp: float = 10.0
    icp_space: list[float] = field(default_factory=list)
    hern: list[float] = field(default_factory=list)
    cpp: float = 83.0
    cbf_frac: float = 1.0
    autoreg_impair: float = 0.0
    tbi_severity: float = 0.0
    head_elevated: bool = False
    venous_obstruction: float = 0.0
    arousal: float = 1.0
    awareness: float = 1.0
    level: int = 0
    avpu: int = 0
    agitation: float = 0.0
    gcs_e: int = 4
    gcs_v: int = 5
    gcs_m: int = 6
    gcs_e_nt: bool = False
    gcs_v_t: bool = False
    gcs_m_nt: bool = False
    limb_resp: list[int] = field(default_factory=list)
    limb_power: list[float] = field(default_factory=list)
    limb_muscle: list[float] = field(default_factory=lambda: [1.0, 1.0, 1.0, 1.0])
    limb_muscle_total: list[float] = field(default_factory=list)
    concussion: float = 0.0
    loc_s: float = 0.0
    amnesia: bool = False
    dai: float = 0.0
    postictal: float = 0.0
    seizure: int = 0
    seizure_t: float = 0.0
    seizure_dur: float = 0.0
    seizure_focus: int = 0
    seizure_total_s: float = 0.0
    status_epilepticus: bool = False
    todd_side: int = -1
    cord_level_complete: int = 99
    cord_level_any: int = 99
    cord_sympathetic: float = 1.0
    cord_resp_phrenic: float = 1.0
    cord_resp_intercostal: float = 1.0
    horner: list[float] = field(default_factory=list)
    nausea: float = 0.0
    vomit_timer: float = 0.0
    language_damage: float = 0.0
    hic15: float = 0.0
    tympanic_rupture: bool = False
    myoclonus: float = 0.0
    convulsive_syncope: float = 0.0
    cushing: float = 0.0
    brain_dead: bool = False
    cbf_demand: float = 1.0
    o2_demand_mult: float = 1.0
    global_depression: float = 1.0
    concussion_loc: float = 0.0
    consciousness: float = 1.0
    cord_cardiac: float = 1.0
    cord_region: list[float] = field(default_factory=list)
    resp_pattern: int = 0
    elastance: float = 0.092
    icp_rest: float = 10.0
    seizure_jerk_hz: float = 0.0
    seizure_phase_end: float = 0.0
    airway_at_risk: bool = False
    limb_path: list[float] = field(default_factory=list)
    limb_testable: list[bool] = field(default_factory=list)
    cord_dirty: bool = True
    cord_shock: float = 0.0  # deepest unresolved spinal shock, for the decay fast-path
    sensory_level: int = 99
    excitability: list[float] = field(default_factory=list)
    hypoxic_injury: float = 0.0
    mass_ml: list[float] = field(default_factory=list)
    cord_cum: list[float] = field(default_factory=list)
    cord_seg: list[float] = field(default_factory=list)


@dataclass(slots=True)
class Autonomic:
    symp: float = 0.2
    catechol: float = 0.2
    para: float = 0.5
    baro_err: float = 0.0
    chemo: float = 0.0
    pain_drive: float = 0.0
    fear: float = 0.0
    cold_drive: float = 0.0
    cushing: float = 0.0
    vasovagal: float = 0.0
    vasovagal_t: float = 0.0
    venous_tone: float = 0.0
    arterial_tone: float = 0.0
    sweat_drive: float = 0.0
    hr_target: float = 70.0
    stress: float = 0.0
    anxiety: float = 0.0
    tone_r: list[float] = field(default_factory=list)
    tone_v: list[float] = field(default_factory=list)
    cardiac_symp: float = 0.2
    thermo_tone: float = 0.0
    tremor: float = 0.0
    piloerection: float = 0.0
    vv_end_t: float = -1.0
    vv_last_t: float = -1e9


@dataclass(slots=True)
class Thermal:
    core: list[float] = field(default_factory=list)
    shell: list[float] = field(default_factory=list)
    blood_c: float = 37.0
    shiver: float = 0.0
    sweat_g_min: float = 0.0
    skin_wet: float = 0.0
    heat_prod_w: float = 80.0
    heat_loss_w: float = 80.0
    cooling_rate_c_h: float = 0.0
    immersed_s: float = 0.0
    last_immersion: int = 0
    warming_w: float = 0.0
    ground_insulated: bool = False
    stage: int = 0
    heat_in_j: float = 0.0
    heat_out_j: float = 0.0
    stored_j: float = 0.0
    infusion_heat_j: float = 0.0
    sbf: list[float] = field(default_factory=list)
    mean_skin_c: float = 33.5
    evap_w: float = 0.0
    core_c: float = 37.0
    core_hist: list[float] = field(default_factory=list)
    shiver_capacity: float = 1.0
    heat_stroke: bool = False


@dataclass(slots=True)
class Coag:
    competence: float = 1.0
    atc: float = 0.0
    fibrinolysis: float = 0.0
    txa: float = 0.0
    inr: float = 1.0
    first_injury_t: float = -1.0
    tissue_injury: float = 0.0
    txa_t: float = -1.0


@dataclass(slots=True)
class DrugState:
    drug: str = ""
    c1_mg: float = 0.0
    c2_mg: float = 0.0
    depot_mg: float = 0.0
    ce: float = 0.0
    infusion_mg_s: float = 0.0
    total_mg: float = 0.0
    first_t: float = 0.0
    last_t: float = 0.0


@dataclass(slots=True)
class Pharm:
    drugs: list[DrugState] = field(default_factory=list)
    effects: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class Pain:
    input: float = 0.0
    nociception: float = 0.0
    perceived: float = 0.0
    analgesia: float = 0.0
    by_region: dict[str, float] = field(default_factory=dict)
    top_region: str = ""
    movement: float = 0.0
    expression: float = 0.0
    prev_perceived: float = 0.0


@dataclass(slots=True)
class Wound:
    id: int = 0
    injury_id: int = 0
    px: float = 0.0
    py: float = 0.0
    pz: float = 0.0
    nx: float = 0.0
    ny: float = 0.0
    nz: float = 1.0
    region: str = ""
    kind: str = "entry"
    size_mm: float = 5.0
    structures_hit: list[str] = field(default_factory=list)
    bleed_site_ids: list[int] = field(default_factory=list)
    dressing_state: str = "none"
    dressing_absorbed_ml: float = 0.0
    visible_bone: bool = False
    t: float = 0.0
    mechanism: str = ""


@dataclass(slots=True)
class BleedSite:
    id: int = 0
    injury_id: int = 0
    source_structure: str = ""
    compartment_from: int = 0
    destination: str = "external"
    hole_conductance: float = 0.0
    character: str = "venous"
    compressibility: str = "yes"
    pressure_frac: float = 1.0
    applied_pressure: float = 0.0
    packing: float = 0.0
    hemostatic_agent: float = 0.0
    clot_strength: float = 0.0
    spasm: float = 0.0
    occlusion: float = 0.0
    rate_ml_s: float = 0.0
    total_ml: float = 0.0
    cap_ml: float = 0.0
    wound_id: int = -1
    limb: str = ""
    region: str = ""
    pos_y: float = 0.0
    retract: float = 1.0
    active: bool = True
    t: float = 0.0
    dislodged: int = 0
    g_eff: float = 0.0
    node: int = -1
    node_reg: int = -1
    p_dest: float = 0.0
    pf_eff: float = 1.0
    clot_sbp: float = 120.0
    fixed_rate: float = 0.0
    fixed_now: float = 0.0


@dataclass(slots=True)
class Device:
    id: int = 0
    kind: str = ""
    target: str = ""
    status: int = 0
    t_start: float = 0.0
    t_done: float = 0.0
    params: dict[str, float] = field(default_factory=dict)
    sparams: dict[str, str] = field(default_factory=dict)
    effective: float = 0.0
    outcome: str = ""
    removed_t: float = -1.0


@dataclass(slots=True)
class Covering:
    id: str = ""
    regions: list[str] = field(default_factory=list)
    clo: float = 0.5
    wet: float = 0.0
    kind: str = "clothing"
    vapor_barrier: bool = False
    heat_w: float = 0.0
    heat_until_t: float = 0.0
    water_cap_g: float = 400.0


@dataclass(slots=True)
class BodyGraph:
    structures: dict[str, Structure] = field(default_factory=dict)
    touched_ids: list[str] = field(default_factory=list)


@dataclass(slots=True)
class LimbState:
    """Muscle of one limb: ischemia, necrosis, nerve function and metabolites trapped
    behind an occlusion (tourniquet, crush, compartment syndrome) until reperfusion."""
    ischemia_min: float = 0.0
    necrosis: float = 0.0
    nerve: float = 1.0
    nerve_dose_min: float = 0.0
    trapped_k_meq: float = 0.0
    trapped_lactate_mmol: float = 0.0
    trapped_myoglobin_mg: float = 0.0
    crush_kg: float = 0.0
    crush_start_t: float = -1.0
    crush_end_t: float = -1.0
    crushed: bool = False
    occluded: bool = False
    edema_ml: float = 0.0
    comp_p: float = 8.0
    comp_dose_min: float = 0.0
    released_k_meq: float = 0.0
    perfusion: float = 1.0


@dataclass(slots=True)
class SkinState:
    """Derived appearance of one skin region (spec 11.5), recomputed at the thermal rate."""
    region: str = ""
    perfusion: float = 1.0
    temp_c: float = 33.5
    sweat: float = 0.0
    wetness: float = 0.0
    pallor: float = 0.0
    cyanosis: float = 0.0
    mottling: float = 0.0
    flush: float = 0.0
    goosebumps: float = 0.0
    crt_s: float = 1.5
    color: int = 0
    temp_word: int = 0
    moisture: int = 0


@dataclass(slots=True)
class Patient:
    TRANSIENT: ClassVar[tuple] = ("explain", "body")
    id: int = 0
    template: str = "adult_male"
    demographics: Demographics = field(default_factory=Demographics)
    traits: Traits = field(default_factory=Traits)
    base: Baselines = field(default_factory=Baselines)
    tier: int = 2
    tier_requested: int = 2
    demoted_t: float = -100.0
    pose: int = 0
    posture_placed: bool = False  # True once a command/intervention sets the pose explicitly;
    # otherwise posture follows consciousness (stand while responsive, collapse when incapacitated)
    body: BodyGraph = field(default_factory=BodyGraph)
    cv: Cardio = field(default_factory=Cardio)
    blood: Blood = field(default_factory=Blood)
    fluids: FluidCompartments = field(default_factory=FluidCompartments)
    infusions: list[Infusion] = field(default_factory=list)
    resp: Resp = field(default_factory=Resp)
    neuro: Neuro = field(default_factory=Neuro)
    autonomic: Autonomic = field(default_factory=Autonomic)
    thermal: Thermal = field(default_factory=Thermal)
    metabolic: Metabolic = field(default_factory=Metabolic)
    coag: Coag = field(default_factory=Coag)
    pharm: Pharm = field(default_factory=Pharm)
    pain: Pain = field(default_factory=Pain)
    wounds: list[Wound] = field(default_factory=list)
    bleeds: list[BleedSite] = field(default_factory=list)
    devices: list[Device] = field(default_factory=list)
    clothing: list[Covering] = field(default_factory=list)
    limbs: list[LimbState] = field(default_factory=list)
    skin: list[SkinState] = field(default_factory=list)
    status: int = 0
    death_cause: str = ""
    death_t: float = -1.0
    rng: PatientRNG = field(default_factory=PatientRNG)
    explain: ExplainBuffer = field(default_factory=ExplainBuffer)
    next_id: int = 1
    injury_count: int = 0
    last_slow_t: float = 0.0
    last_thermal_t: float = 0.0
    last_step_t: float = 0.0
    stagger: int = 0
    next_fast: int = 0
    next_resp: int = 0
    next_slow: int = 0
    next_thermal: int = 0
    mode: int = 2
    handling: float = 0.0
    spinal_restricted: bool = False
    pinned: bool = False
    flags: dict[str, float] = field(default_factory=dict)
    prev: dict[str, float] = field(default_factory=dict)

    def new_id(self) -> int:
        i = self.next_id
        self.next_id += 1
        return i
