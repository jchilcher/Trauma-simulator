"""Reference scenarios (spec 16.2): every assertion in scenarios/reference/*.json passes.

Milestone gates name the scenarios that must pass; scenarios for later milestones are
added to GATED as their milestone lands."""
import os

import pytest

from traumasim.io.scenario import load_scenario, run_scenario, validate_scenario

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "scenarios", "reference")
GATED = ["R1_rest", "R2_hemorrhage_classes", "R3_femoral_gsw_tourniquet", "R4_venous_tourniquet",
         "R5_tension_pneumothorax_needle", "R6_cardiac_tamponade_pea",
         "R14_massive_transfusion",
         "R7_epidural_lucid_interval", "R8_diffuse_tbi_secondary_insult",
         "R9_contusion_seizure_midazolam", "R10_complete_c5_cord",
         "R11_cold_wet_hemorrhage_hpmk", "R12_cold_water_immersion",
         "R13_opioid_overdose_naloxone", "R17_burn_shock",
         "R18_hypoglycemia_dextrose", "R19_crush_release_hyperkalemia",
         "R20_mass_casualty"]


def test_all_reference_files_validate():
    names = sorted(f for f in os.listdir(REF) if f.endswith(".json"))
    assert names
    for n in names:
        sc = load_scenario(os.path.join(REF, n))
        assert validate_scenario(sc) == [], n


@pytest.mark.parametrize("name", GATED)
def test_reference_scenario(name):
    sc = load_scenario(os.path.join(REF, name + ".json"))
    res = run_scenario(sc)
    failed = [c for c in res.checks if not c["ok"]]
    assert not failed, failed
