"""Patient generation: demographics, traits, derived baselines, subsystem init."""
from __future__ import annotations

import math

from traumasim.core.data import Data
from traumasim.core.patient import Patient
from traumasim.core.rng import Rng, PatientRNG, mix_seed, str_seed
from traumasim.core.units import SECONDS_PER_HOUR


def _bn(rng: Rng, spec: dict) -> float:
    return rng.bounded_normal(spec["mean"], spec["sd"], spec["lo"], spec["hi"])


def sample_demographics(p: Patient, data: Data, template: str, overrides: dict, rng: Rng) -> None:
    tt = data.t("patients/templates")
    tpl = tt["templates"].get(template, tt["templates"]["adult"])
    sex_s = tpl.get("sex", "random")
    if "sex" in overrides:
        sex_s = overrides["sex"]
    if sex_s == "random":
        sex_s = "male" if rng.chance(0.5) else "female"
    d = p.demographics
    d.sex = 0 if sex_s == "male" else 1
    ds = tt["demographics"][sex_s]
    age_rng = tpl.get("age", [18, 55])
    fixed = tpl.get("fixed", {})
    d.age = float(fixed["age"]) if "age" in fixed else age_rng[0] + rng.uniform() * (age_rng[1] - age_rng[0])
    d.height_m = float(fixed["height_m"]) if "height_m" in fixed else _bn(rng, ds["height_m"])
    if "mass_kg" in fixed:
        d.mass_kg = float(fixed["mass_kg"])
    else:
        d.mass_kg = _bn(rng, ds["bmi"]) * d.height_m * d.height_m
    d.body_fat_frac = float(fixed["body_fat_frac"]) if "body_fat_frac" in fixed else _bn(rng, ds["body_fat_frac"])
    fit_spec = tpl.get("fitness", ds["fitness"])
    d.fitness = float(fixed["fitness"]) if "fitness" in fixed else _bn(rng, fit_spec)
    for k in ("age", "height_m", "mass_kg", "body_fat_frac", "fitness"):
        if k in overrides:
            setattr(d, k, float(overrides[k]))
    amax = float(tt["demographics"]["age_max"])
    if d.age > amax:
        d.age = amax
    tr = p.traits
    ts = tt["traits"]
    at_mean = bool(tpl.get("traits_at_mean", False))
    for name in ("baro_gain", "catechol_sens", "pain_tolerance", "seizure_threshold",
                 "shiver_gain", "coag_reserve", "hemorrhage_tolerance", "autoreg_lower_mmhg",
                 "airway_difficulty", "vasovagal"):
        v = ts[name]["mean"] if at_mean else _bn(rng, ts[name])
        setattr(tr, name, float(v))
    tr.language_left = True if at_mean else rng.chance(ts["language_left_prob"])
    to = overrides.get("traits", {})
    for k in to:
        if hasattr(tr, k):
            setattr(tr, k, type(getattr(tr, k))(to[k]))


def derive_baselines(p: Patient, data: Data, rng: Rng) -> None:
    b = data.t("patients/baselines")
    d = p.demographics
    sx = "male" if d.sex == 0 else "female"
    base = p.base
    bv_kg = b["blood_volume_ml_per_kg"][sx]
    fat_adj = 1.0 - b["blood_volume_fat_coef"] * (d.body_fat_frac - b["blood_volume_fat_ref"][sx])
    base.blood_volume_ml = bv_kg * d.mass_kg * fat_adj
    base.hb = _bn(rng, b["hb_g_dl"][sx])
    base.hct = base.hb / b["mchc_g_dl"]
    base.platelets = _bn(rng, b["platelets_e9_l"])
    base.fibrinogen = _bn(rng, b["fibrinogen_g_l"])
    hr = b["hr_rest"]
    base.hr = hr["unfit"] + (hr["fit"] - hr["unfit"]) * d.fitness + rng.normal(0.0, hr["sd"])
    base.max_hr = b["max_hr_intercept"] - d.age
    m = b["mifflin"]
    kcal = m["mass"] * d.mass_kg + m["height_cm"] * d.height_m * 100.0 + m["age"] * d.age + m[sx]
    base.bmr_w = kcal * 4184.0 / 86400.0
    base.vo2_ml_min = base.bmr_w / b["j_per_ml_o2"] * 60.0
    base.vco2_ml_min = base.vo2_ml_min * b["rq"]
    lung = b["lung_ers1993"][sx]
    base.tlc_ml = 1000.0 * (lung["tlc"][0] * d.height_m + lung["tlc"][1] * d.age + lung["tlc"][2])
    base.frc_ml = 1000.0 * (lung["frc"][0] * d.height_m + lung["frc"][1] * d.age + lung["frc"][2])
    ib = b["ibw"]
    ibw = ib[sx] + ib["per_cm_over_152"] * (d.height_m * 100.0 - 152.4)
    base.vt_ml = b["vt_ml_per_kg_ibw"] * ibw
    base.dead_space_ml = b["dead_space_ml_per_kg_ibw"] * ibw
    base.rr = b["rr_rest"]
    base.bsa_m2 = 0.007184 * (d.mass_kg ** 0.425) * ((d.height_m * 100.0) ** 0.725)
    base.heat_capacity_j_k = b["specific_heat_j_kg_k"] * d.mass_kg
    base.ecf_l = b["ecf_l_per_kg"] * d.mass_kg
    base.map_set = b["map_set"]
    base.glucose = b["glucose_mg_dl"]
    cw = b["chest_wall_mm"]
    bmi = d.mass_kg / (d.height_m * d.height_m)
    cwm = cw["base"] + cw["per_bmi_over_20"] * (bmi - 20.0) + (cw["female_add"] if d.sex == 1 else 0.0)
    base.chest_wall_mm = rng.bounded_normal(cwm, cw["sd"], cw["lo"], cw["hi"])


def create_patient(world, pid: int, template: str, overrides: dict) -> Patient:
    data = world.data
    p = Patient()
    p.id = pid
    p.template = template
    p.stagger = pid
    p.rng = PatientRNG.create(world.seed, pid)
    spawn_rng = Rng.from_seed(mix_seed(mix_seed(world.seed, pid + 1), str_seed("spawn")))
    sample_demographics(p, data, template, overrides, spawn_rng)
    derive_baselines(p, data, spawn_rng)
    p.explain.enabled = world.config.explain
    from traumasim.physio import setup
    setup.init_subsystems(p, world, overrides)
    p.last_step_t = world.t
    return p


def hours(t: float) -> float:
    return t / SECONDS_PER_HOUR


def safe_exp(x: float) -> float:
    if x > 60.0:
        x = 60.0
    return math.exp(x)
