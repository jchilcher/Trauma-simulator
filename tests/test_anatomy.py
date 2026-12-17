from traumasim.anatomy.graph import build_body


def test_counts_and_mirroring(data):
    defs = data.structure_defs
    bones = [s for s in defs.values() if s["kind"] == "bone"]
    assert len(bones) == 206
    assert len(set(defs)) == len(data.structure_order)
    # mirrored pairs are x-symmetric
    for sid, d in defs.items():
        if d["kind"] == "bone" and sid.endswith("_L") and sid[:-2] + "_R" in defs and d["capsules"]:
            r = defs[sid[:-2] + "_R"]
            c, cr = d["capsules"][0], r["capsules"][0]
            assert abs(c.ax + cr.ax) < 1e-9 and abs(c.ay - cr.ay) < 1e-9


def test_required_structures(data):
    req = ["femur_L", "femur_R", "hip_bone_L", "vert_C1", "vert_L5", "sacrum", "coccyx", "stapes_R", "hyoid",
           "acl_L", "pcl_R", "deltoid_L", "pubic_symphysis", "scapholunate_L", "tfcc_R",
           "ascending_aorta", "aortic_arch", "middle_meningeal_L", "superficial_femoral_artery_L",
           "profunda_femoris_R", "popliteal_artery_L", "lad", "rca", "renal_artery_L", "pulmonary_trunk",
           "svc", "ivc_hepatic", "portal_vein", "dural_sinuses", "great_saphenous_R",
           "cn3_L", "cn6_R", "phrenic_L", "median_L", "sciatic_R", "common_peroneal_L", "cervical_sympathetic_chain_R",
           "cord_C1", "cord_S5", "liver", "spleen", "kidney_L", "lung_middle_lobe_R", "heart", "pericardium",
           "diaphragm", "thyroid", "leg_deep_posterior_L", "forearm_mobile_wad_R", "brain_medulla", "eye_L",
           "skin_scalp", "skin_foot_R"]
    for r in req:
        assert r in data.structure_defs, r


def test_skin_tbsa_sums_to_one(data):
    tot = sum(d["tbsa_frac"] for d in data.structure_defs.values() if d["kind"] == "skin")
    skins = [d for d in data.structure_defs.values() if d["kind"] == "skin"]
    assert len(skins) >= 20
    assert abs(tot - 1.0) < 1e-6


def test_vessels_map_to_compartments(data):
    ci = data.circ
    for d in data.structure_defs.values():
        if d["kind"] != "vessel":
            continue
        comp = d["compartment_id"]
        assert comp in ci.index or comp + "_bed" in ci.index, d["id"]


def test_geometry_in_body_bounds(data):
    for d in data.structure_defs.values():
        for c in d["capsules"]:
            for x, y, z in ((c.ax, c.ay, c.az), (c.bx, c.by, c.bz)):
                assert -0.4 < x < 0.4 and -0.01 < y < 1.76 and -0.15 < z < 0.3, d["id"]


def test_body_graph_build(data):
    b = build_body(data, 1.80)
    assert len(b.structures) > 500
    assert b.structures["femur_L"].bleed_capacity_ml > 1000
    assert b.structures["superficial_femoral_artery_L"].compartment_id == "leg_L"
