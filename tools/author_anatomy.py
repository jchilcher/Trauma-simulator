"""Authoring script for data/anatomy/*.json (run once; output is committed data).

Geometry: rest pose (anatomical position), 1.75 m reference adult, meters, body frame per
spec section 5: origin between heels on the ground, Y up, +Z anterior, +X patient's left.
Only the LEFT side is authored for paired structures (side "both"); the loader mirrors.
Strings containing "{s}" are replaced by the side suffix ("L"/"R") when mirrored.

Coordinates are approximations from standard adult proportions (target +/-2 cm for major
structures); see data/SOURCES.md (anatomy section).

    python tools/author_anatomy.py
"""
from __future__ import annotations

import json
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "anatomy")
ZO = 0.05  # forward offset of the body axis relative to the heel origin

S: list[dict] = []


def P(x, y, z):
    return (x, y, z + ZO)


def cap(a, b, r):
    return [round(a[0], 4), round(a[1], 4), round(a[2], 4), round(b[0], 4), round(b[1], 4),
            round(b[2], 4), round(r, 4)]


def chain(pts, r):
    return [cap(pts[i], pts[i + 1], r) for i in range(len(pts) - 1)]


def ball(c, r):
    return [cap(c, c, r)]


def add(id, name, kind, region, shapes, side="both", tissue="soft", pain=0.3, perf="",
        **kw):
    d = {"id": id, "name": name, "kind": kind, "side": side, "region": region,
         "tissue": tissue, "pain": pain, "perf": perf, "shapes": shapes}
    d.update(kw)
    S.append(d)


def bone(id, name, region, shapes, side="both", perf="trunk", bleed=0.0, group="", pain=0.9):
    add(id, name, "bone", region, shapes, side=side, tissue="bone", pain=pain, perf=perf,
        bleed_capacity_ml=bleed, group=group or id)


# ----------------------------------------------------------------------------- landmarks
VERT_Y = {}
VERT_Z = {}
cy = [1.565, 1.548, 1.533, 1.518, 1.503, 1.488, 1.472]
for i in range(7):
    VERT_Y["C%d" % (i + 1)] = cy[i]
    VERT_Z["C%d" % (i + 1)] = -0.02 - 0.004 * i
for i in range(12):
    VERT_Y["T%d" % (i + 1)] = 1.45 - 0.0282 * i
    # kyphosis: deepest near T6
    VERT_Z["T%d" % (i + 1)] = -0.05 - 0.025 * (1.0 - abs(i - 5) / 6.0)
for i in range(5):
    VERT_Y["L%d" % (i + 1)] = 1.11 - 0.03 * i
    VERT_Z["L%d" % (i + 1)] = -0.045 + 0.012 * (1.0 - abs(i - 2) / 2.0)
BODY_R = {"C": 0.009, "T": 0.013, "L": 0.019}


def vpos(level):
    return P(0.0, VERT_Y[level], VERT_Z[level])


# ================================================================================ BONES
# --- skull (22)
bone("frontal", "Frontal bone", "head", chain([P(-0.05, 1.69, 0.06), P(0.05, 1.69, 0.06)], 0.035),
     side="mid", perf="brain", group="skull")
bone("parietal_{s}", "Parietal bone", "head", chain([P(0.06, 1.72, 0.02), P(0.065, 1.69, -0.05)], 0.03),
     perf="brain", group="skull")
bone("temporal_{s}", "Temporal bone", "head", chain([P(0.07, 1.64, 0.02), P(0.068, 1.62, -0.03)], 0.025),
     perf="brain", group="skull")
bone("occipital", "Occipital bone", "head", chain([P(-0.04, 1.63, -0.085), P(0.04, 1.63, -0.085)], 0.03),
     side="mid", perf="brain", group="skull")
bone("sphenoid", "Sphenoid bone", "head", chain([P(-0.035, 1.61, 0.02), P(0.035, 1.61, 0.02)], 0.012),
     side="mid", perf="brain", group="skull")
bone("ethmoid", "Ethmoid bone", "head", ball(P(0.0, 1.635, 0.055), 0.013), side="mid", perf="brain",
     group="skull")
bone("mandible", "Mandible", "face", chain([P(-0.05, 1.575, 0.0), P(-0.04, 1.53, 0.05), P(0.0, 1.515, 0.085),
                                              P(0.04, 1.53, 0.05), P(0.05, 1.575, 0.0)], 0.009),
     side="mid", perf="brain", group="face")
bone("maxilla_{s}", "Maxilla", "face", ball(P(0.022, 1.585, 0.07), 0.018), perf="brain", group="face")
bone("zygomatic_{s}", "Zygomatic bone", "face", ball(P(0.055, 1.61, 0.06), 0.012), perf="brain", group="face")
bone("nasal_{s}", "Nasal bone", "face", ball(P(0.006, 1.625, 0.095), 0.005), perf="brain", group="face")
bone("lacrimal_{s}", "Lacrimal bone", "face", ball(P(0.02, 1.635, 0.072), 0.004), perf="brain", group="face")
bone("palatine_{s}", "Palatine bone", "face", ball(P(0.01, 1.575, 0.04), 0.006), perf="brain", group="face")
bone("inferior_nasal_concha_{s}", "Inferior nasal concha", "face", ball(P(0.012, 1.595, 0.06), 0.005),
     perf="brain", group="face")
bone("vomer", "Vomer", "face", ball(P(0.0, 1.595, 0.06), 0.006), side="mid", perf="brain", group="face")
# --- ossicles (6)
for nm, dx in (("malleus", 0.0), ("incus", 0.002), ("stapes", 0.004)):
    bone(nm + "_{s}", nm.capitalize(), "head", ball(P(0.062 - dx, 1.625, 0.0), 0.002), perf="brain",
         group="ossicles", pain=0.3)
# --- hyoid (1)
bone("hyoid", "Hyoid bone", "neck", chain([P(-0.018, 1.51, 0.03), P(0.018, 1.51, 0.03)], 0.004), side="mid",
     group="hyoid")
# --- vertebrae (26)
for lv in VERT_Y:
    rr = BODY_R[lv[0]]
    c = vpos(lv)
    h = 0.006 if lv[0] == "C" else (0.01 if lv[0] == "T" else 0.012)
    spin = -0.045 if lv[0] == "C" else (-0.05 if lv[0] == "T" else -0.055)
    bone("vert_" + lv, lv + " vertebra", "spine",
         [cap((c[0], c[1] - h, c[2]), (c[0], c[1] + h, c[2]), rr),
          cap((c[0], c[1], c[2] - rr), (c[0], c[1] - 0.01, c[2] + spin), 0.006)],
         side="mid", perf="trunk", group="spine_" + {"C": "cervical", "T": "thoracic", "L": "lumbar"}[lv[0]],
         bleed=50.0 if lv[0] != "C" else 20.0)
bone("sacrum", "Sacrum", "pelvis", chain([P(0.0, 0.975, -0.06), P(0.0, 0.92, -0.085), P(0.0, 0.875, -0.095)], 0.03),
     side="mid", perf="trunk", bleed=300.0, group="pelvis")
bone("coccyx", "Coccyx", "pelvis", chain([P(0.0, 0.87, -0.095), P(0.0, 0.845, -0.08)], 0.008), side="mid",
     perf="trunk", group="pelvis")
# --- thorax: sternum + 24 ribs
bone("sternum", "Sternum", "chest", chain([P(0.0, 1.44, 0.075), P(0.0, 1.34, 0.095), P(0.0, 1.26, 0.105)], 0.013),
     side="mid", perf="trunk", bleed=150.0, group="sternum")
RIB_HALFW = [0.07, 0.095, 0.115, 0.13, 0.14, 0.145, 0.148, 0.148, 0.145, 0.14, 0.13, 0.115]
for i in range(12):
    n = i + 1
    lv = "T%d" % n
    y0 = VERT_Y[lv]
    z0 = VERT_Z[lv]
    hw = RIB_HALFW[i]
    drop = 0.03 + 0.008 * i
    zf = 0.07 + 0.003 * min(i, 6) if n <= 10 else 0.0
    pts = [P(0.02, y0, z0 - 0.005), P(hw * 0.75, y0 - 0.01, z0 - 0.03 if n > 2 else z0),
           P(hw, y0 - drop * 0.5, -0.01)]
    if n <= 10:
        pts.append(P(hw * 0.75, y0 - drop, zf * 0.8))
        pts.append(P(0.02 if n <= 7 else hw * 0.5, y0 - drop * (1.15 if n <= 7 else 1.3), zf))
    elif n == 11:
        pts.append(P(hw * 0.85, y0 - drop * 0.9, 0.04))
    bone("rib%d_{s}" % n, "Rib %d" % n, "chest", chain(pts, 0.0065), perf="trunk", bleed=100.0,
         group="rib")
# --- pectoral girdle (4)
bone("clavicle_{s}", "Clavicle", "shoulder", chain([P(0.02, 1.435, 0.07), P(0.09, 1.445, 0.05), P(0.17, 1.455, 0.0)], 0.008),
     perf="arm_{s}", bleed=100.0)
bone("scapula_{s}", "Scapula", "shoulder", chain([P(0.09, 1.42, -0.1), P(0.11, 1.30, -0.115)], 0.028) +
     chain([P(0.07, 1.40, -0.11), P(0.17, 1.44, -0.05)], 0.008), perf="arm_{s}", bleed=200.0)
# --- upper limb (30 per side)
bone("humerus_{s}", "Humerus", "upper_arm", chain([P(0.19, 1.41, -0.01), P(0.21, 1.25, -0.015), P(0.225, 1.115, -0.02)], 0.014),
     perf="arm_{s}", bleed=600.0)
bone("radius_{s}", "Radius", "forearm", chain([P(0.245, 1.10, -0.005), P(0.27, 0.855, 0.015)], 0.009),
     perf="arm_{s}", bleed=250.0)
bone("ulna_{s}", "Ulna", "forearm", chain([P(0.215, 1.115, -0.03), P(0.245, 0.855, 0.0)], 0.009),
     perf="arm_{s}", bleed=250.0)
CARPALS = [("scaphoid", 0.272, 0.838), ("lunate", 0.258, 0.84), ("triquetrum", 0.245, 0.838),
           ("pisiform", 0.24, 0.836), ("trapezium", 0.278, 0.818), ("trapezoid", 0.268, 0.818),
           ("capitate", 0.256, 0.818), ("hamate", 0.244, 0.818)]
for nm, x, y in CARPALS:
    bone(nm + "_{s}", nm.capitalize(), "hand", ball(P(x, y, 0.012 + (0.008 if nm == "pisiform" else 0.0)), 0.006),
         perf="arm_{s}", group="carpals", pain=0.7)
MC_X = [0.29, 0.274, 0.26, 0.247, 0.236]
for k in range(5):
    if k == 0:
        a, b = P(0.283, 0.81, 0.02), P(0.3, 0.775, 0.04)
    else:
        a, b = P(MC_X[k] - 0.002, 0.808, 0.012), P(MC_X[k], 0.745, 0.016)
    bone("metacarpal%d_{s}" % (k + 1), "Metacarpal %s" % "I II III IV V".split()[k], "hand", chain([a, b], 0.0045),
         perf="arm_{s}", group="metacarpals", pain=0.7)
FINGER_NAMES = ["thumb", "index", "middle", "ring", "little"]
for k in range(5):
    if k == 0:
        segs = [("proximal", P(0.30, 0.775, 0.04), P(0.307, 0.75, 0.05)),
                ("distal", P(0.307, 0.75, 0.05), P(0.31, 0.73, 0.055))]
    else:
        L = [0.04, 0.025, 0.02] if k != 2 else [0.045, 0.028, 0.021]
        y = 0.745
        segs = []
        for nm, ln in zip(("proximal", "middle", "distal"), L):
            segs.append((nm, P(MC_X[k], y, 0.016), P(MC_X[k], y - ln, 0.018)))
            y -= ln
    for nm, a, b in segs:
        bone("phalanx_%s_%s_{s}" % (FINGER_NAMES[k], nm), "%s phalanx of %s" % (nm.capitalize(), FINGER_NAMES[k]),
             "hand", chain([a, b], 0.004), perf="arm_{s}", group="phalanges_hand", pain=0.7)
# --- pelvic girdle (2)
bone("hip_bone_{s}", "Hip bone (os coxae)", "pelvis",
     chain([P(0.04, 0.975, -0.075), P(0.11, 1.03, -0.03), P(0.13, 1.04, 0.02), P(0.11, 0.98, 0.04)], 0.012) +
     chain([P(0.09, 0.935, 0.0), P(0.05, 0.905, 0.06), P(0.005, 0.885, 0.07)], 0.011) +
     chain([P(0.09, 0.935, 0.0), P(0.065, 0.865, -0.045)], 0.012) +
     ball(P(0.09, 0.935, 0.0), 0.028),
     perf="trunk", bleed=1500.0, group="pelvis")
# --- lower limb (30 per side)
bone("femur_{s}", "Femur", "thigh", chain([P(0.09, 0.925, 0.0), P(0.155, 0.89, -0.01), P(0.13, 0.72, 0.0),
                                           P(0.10, 0.515, -0.005)], 0.016),
     perf="leg_{s}", bleed=1250.0)
bone("patella_{s}", "Patella", "knee", ball(P(0.10, 0.505, 0.045), 0.02), perf="leg_{s}", bleed=50.0)
bone("tibia_{s}", "Tibia", "leg", chain([P(0.095, 0.48, 0.0), P(0.09, 0.29, 0.005), P(0.085, 0.095, 0.0)], 0.016),
     perf="leg_{s}", bleed=500.0)
bone("fibula_{s}", "Fibula", "leg", chain([P(0.128, 0.465, -0.02), P(0.12, 0.27, -0.02), P(0.115, 0.08, -0.015)], 0.008),
     perf="leg_{s}", bleed=150.0)
# feet: body axis offset does not apply; author directly (heel at z=0)
TARSALS = [("calcaneus", [cap((0.09, 0.03, 0.005), (0.09, 0.035, 0.06), 0.022)]),
           ("talus", ball((0.088, 0.065, 0.055), 0.018)),
           ("navicular", ball((0.075, 0.055, 0.085), 0.011)),
           ("cuboid", ball((0.105, 0.035, 0.095), 0.011)),
           ("medial_cuneiform", ball((0.068, 0.045, 0.105), 0.008)),
           ("intermediate_cuneiform", ball((0.08, 0.05, 0.108), 0.007)),
           ("lateral_cuneiform", ball((0.092, 0.047, 0.108), 0.007))]
for nm, shp in TARSALS:
    bone(nm + "_{s}", nm.replace("_", " ").capitalize(), "foot", shp, perf="leg_{s}", group="tarsals",
         bleed=150.0 if nm == "calcaneus" else 20.0, pain=0.8)
MT_X = [0.065, 0.078, 0.09, 0.102, 0.114]
for k in range(5):
    bone("metatarsal%d_{s}" % (k + 1), "Metatarsal %s" % "I II III IV V".split()[k], "foot",
         chain([(MT_X[k], 0.035, 0.115), (MT_X[k] - 0.004, 0.018, 0.175 - 0.006 * k)], 0.006 if k == 0 else 0.0045),
         perf="leg_{s}", group="metatarsals", pain=0.7)
TOES = ["hallux", "second", "third", "fourth", "fifth"]
for k in range(5):
    x = MT_X[k] - 0.004
    z = 0.175 - 0.006 * k
    names = ("proximal", "distal") if k == 0 else ("proximal", "middle", "distal")
    for nm in names:
        ln = 0.02 if nm == "proximal" else 0.01
        bone("phalanx_%s_%s_{s}" % (TOES[k], nm), "%s phalanx of %s toe" % (nm.capitalize(), TOES[k]), "foot",
             chain([(x, 0.014, z), (x, 0.012, z + ln)], 0.004), perf="leg_{s}", group="phalanges_foot", pain=0.6)
        z += ln

# ======================================================================= JOINTS/LIGAMENTS
def lig(id, name, region, c, r=0.01, perf="trunk", side="both", rng=(0.0, 0.0), bones=()):
    add(id, name, "ligament", region, ball(c, r), side=side, tissue="ligament", pain=0.6, perf=perf,
        range_min_deg=rng[0], range_max_deg=rng[1], bones=list(bones))


for reg, lvls in (("cervical", ("C3", "C5")), ("thoracic", ("T4", "T9")), ("lumbar", ("L2", "L4"))):
    a, b = vpos(lvls[0]), vpos(lvls[1])
    rr = BODY_R[lvls[0][0]]
    add("all_" + reg, "Anterior longitudinal ligament (%s)" % reg, "ligament", "spine",
        [cap((0, a[1], a[2] + rr), (0, b[1], b[2] + rr), 0.004)], side="mid", tissue="ligament", pain=0.5)
    add("pll_" + reg, "Posterior longitudinal ligament (%s)" % reg, "ligament", "spine",
        [cap((0, a[1], a[2] - rr), (0, b[1], b[2] - rr), 0.004)], side="mid", tissue="ligament", pain=0.5)
    add("flavum_" + reg, "Ligamentum flavum (%s)" % reg, "ligament", "spine",
        [cap((0, a[1], a[2] - rr - 0.018), (0, b[1], b[2] - rr - 0.018), 0.004)], side="mid", tissue="ligament", pain=0.5)
    add("interspinous_" + reg, "Interspinous ligament (%s)" % reg, "ligament", "spine",
        [cap((0, a[1], a[2] - rr - 0.03), (0, b[1], b[2] - rr - 0.03), 0.004)], side="mid", tissue="ligament", pain=0.5)
lig("atlanto_occipital", "Atlanto-occipital joint", "neck", P(0, 1.575, -0.02), side="mid", rng=(-15, 15))
lig("atlantoaxial", "Atlantoaxial joint", "neck", P(0, 1.556, -0.02), side="mid", rng=(-40, 40))
lig("glenohumeral_capsule_{s}", "Glenohumeral capsule", "shoulder", P(0.18, 1.41, -0.01), 0.022, perf="arm_{s}",
    rng=(-60, 180), bones=("humerus_{s}", "scapula_{s}"))
lig("coracoclavicular_{s}", "Coracoclavicular ligament", "shoulder", P(0.15, 1.43, 0.01), perf="arm_{s}")
lig("acromioclavicular_{s}", "Acromioclavicular ligament", "shoulder", P(0.17, 1.455, -0.005), perf="arm_{s}")
lig("elbow_ucl_{s}", "Ulnar collateral ligament (elbow)", "elbow", P(0.205, 1.11, -0.02), perf="arm_{s}",
    rng=(0, 145), bones=("humerus_{s}", "ulna_{s}"))
lig("elbow_rcl_{s}", "Radial collateral ligament (elbow)", "elbow", P(0.245, 1.11, -0.015), perf="arm_{s}")
lig("annular_{s}", "Annular ligament", "elbow", P(0.243, 1.098, -0.005), 0.008, perf="arm_{s}")
lig("scapholunate_{s}", "Scapholunate ligament", "hand", P(0.265, 0.839, 0.012), 0.004, perf="arm_{s}",
    rng=(-70, 80), bones=("radius_{s}", "scaphoid_{s}"))
lig("tfcc_{s}", "Triangular fibrocartilage complex", "hand", P(0.246, 0.85, 0.005), 0.006, perf="arm_{s}")
for nm in ("iliofemoral", "ischiofemoral", "pubofemoral", "ligamentum_teres"):
    dz = {"iliofemoral": 0.02, "ischiofemoral": -0.02, "pubofemoral": 0.015, "ligamentum_teres": 0.0}[nm]
    dx = {"iliofemoral": 0.01, "ischiofemoral": 0.005, "pubofemoral": -0.015, "ligamentum_teres": 0.0}[nm]
    lig(nm + "_{s}", nm.replace("_", " ").capitalize() + " ligament", "hip", P(0.09 + dx, 0.925, dz), 0.01,
        perf="leg_{s}", rng=(-20, 120), bones=("femur_{s}", "hip_bone_{s}"))
for nm, c in (("acl", P(0.1, 0.50, 0.005)), ("pcl", P(0.1, 0.50, -0.015)), ("mcl", P(0.065, 0.50, 0.0)),
              ("lcl", P(0.135, 0.495, -0.01)), ("medial_meniscus", P(0.08, 0.49, 0.0)),
              ("lateral_meniscus", P(0.115, 0.49, 0.0))):
    lig(nm + "_{s}", nm.replace("_", " ").upper() if len(nm) == 3 else nm.replace("_", " ").capitalize(), "knee",
        c, 0.009, perf="leg_{s}", rng=(0, 140), bones=("femur_{s}", "tibia_{s}"))
for nm, c in (("atfl", (0.115, 0.07, 0.07)), ("cfl", (0.115, 0.05, 0.05)), ("ptfl", (0.11, 0.07, 0.035)),
              ("deltoid", (0.07, 0.07, 0.055)), ("syndesmosis", (0.105, 0.11, 0.05))):
    lig(nm + "_{s}", nm.upper() if len(nm) == 4 else nm.capitalize() + " ligament", "ankle", c, 0.007, perf="leg_{s}",
        rng=(-45, 25), bones=("tibia_{s}", "talus_{s}"))
lig("si_anterior_{s}", "Anterior sacroiliac ligament", "pelvis", P(0.045, 0.97, -0.055), perf="trunk")
lig("si_posterior_{s}", "Posterior sacroiliac ligament", "pelvis", P(0.045, 0.975, -0.085), perf="trunk")
lig("sacrospinous_{s}", "Sacrospinous ligament", "pelvis", P(0.035, 0.885, -0.07), perf="trunk")
lig("sacrotuberous_{s}", "Sacrotuberous ligament", "pelvis", P(0.04, 0.87, -0.08), perf="trunk")
lig("pubic_symphysis", "Pubic symphysis", "pelvis", P(0.0, 0.885, 0.075), side="mid", perf="trunk")


# ================================================================================ VESSELS
def vessel(id, name, vtype, region, pts, d_mm, comp, compressible="yes", pfrac=1.0, side="both",
           parent="", pain=0.2):
    add(id, name, "vessel", region, chain(pts, d_mm / 2000.0), side=side, tissue="vessel", pain=pain,
        perf=comp, vtype=vtype, diameter_mm=d_mm, compartment_id=comp, compressible=compressible,
        pressure_frac=pfrac, parent=parent)


A, V = "artery", "vein"
vessel("ascending_aorta", "Ascending aorta", A, "chest", [P(0.0, 1.26, 0.035), P(0.0, 1.36, 0.025)], 30, "aorta",
       "no", side="mid")
vessel("aortic_arch", "Aortic arch", A, "chest", [P(0.0, 1.36, 0.025), P(0.015, 1.385, -0.01), P(0.025, 1.36, -0.045)],
       28, "aorta", "no", side="mid", parent="ascending_aorta")
vessel("descending_thoracic_aorta", "Descending thoracic aorta", A, "chest",
       [P(0.025, 1.36, -0.045), P(0.02, 1.25, -0.05), P(0.012, 1.15, -0.035)], 24, "aorta", "no", side="mid",
       parent="aortic_arch")
vessel("abdominal_aorta_suprarenal", "Abdominal aorta (suprarenal)", A, "abdomen",
       [P(0.012, 1.15, -0.035), P(0.01, 1.09, -0.02)], 22, "aorta", "no", side="mid",
       parent="descending_thoracic_aorta")
vessel("abdominal_aorta_infrarenal", "Abdominal aorta (infrarenal)", A, "abdomen",
       [P(0.01, 1.09, -0.02), P(0.004, 1.01, -0.005)], 18, "aorta", "no", side="mid",
       parent="abdominal_aorta_suprarenal")
vessel("brachiocephalic_trunk", "Brachiocephalic trunk", A, "chest", [P(0.0, 1.37, 0.015), P(-0.015, 1.415, 0.02)],
       12, "aorta", "no", side="mid", parent="aortic_arch")
vessel("common_carotid_{s}", "Common carotid artery", A, "neck", [P(0.02, 1.42, 0.02), P(0.025, 1.49, 0.03)], 7,
       "brain", "yes", 0.98, parent="aortic_arch")
vessel("internal_carotid_{s}", "Internal carotid artery", A, "neck", [P(0.025, 1.49, 0.03), P(0.028, 1.56, 0.0),
                                                                     P(0.02, 1.605, 0.01)], 5, "brain", "no", 0.95,
       parent="common_carotid_{s}")
vessel("external_carotid_{s}", "External carotid artery", A, "neck", [P(0.025, 1.49, 0.03), P(0.035, 1.55, 0.035)],
       4.5, "brain", "yes", 0.9, parent="common_carotid_{s}")
vessel("vertebral_artery_{s}", "Vertebral artery", A, "neck", [P(0.035, 1.42, -0.01), P(0.022, 1.50, -0.025),
                                                               P(0.01, 1.57, -0.03)], 3.5, "brain", "no", 0.92,
       parent="subclavian_artery_{s}")
vessel("basilar_artery", "Basilar artery", A, "head", [P(0.0, 1.57, -0.012), P(0.0, 1.60, -0.005)], 3.5, "brain",
       "no", 0.9, side="mid")
vessel("aca_{s}", "Anterior cerebral artery", A, "head", [P(0.01, 1.61, 0.015), P(0.006, 1.66, 0.04)], 2.5, "brain",
       "no", 0.85)
vessel("mca_{s}", "Middle cerebral artery", A, "head", [P(0.02, 1.61, 0.01), P(0.055, 1.635, 0.01)], 3, "brain",
       "no", 0.85)
vessel("pca_{s}", "Posterior cerebral artery", A, "head", [P(0.006, 1.605, -0.005), P(0.035, 1.62, -0.05)], 2.2,
       "brain", "no", 0.85)
vessel("communicating_arteries", "Circle of Willis communicating arteries", A, "head",
       [P(-0.012, 1.607, 0.0), P(0.012, 1.607, 0.0)], 1.5, "brain", "no", 0.85, side="mid")
vessel("middle_meningeal_{s}", "Middle meningeal artery", A, "head",
       [P(0.055, 1.605, 0.0), P(0.07, 1.64, 0.005), P(0.072, 1.68, 0.0)], 2.0, "brain", "no", 0.8)
vessel("subclavian_artery_{s}", "Subclavian artery", A, "shoulder", [P(0.02, 1.405, 0.01), P(0.08, 1.425, 0.01),
                                                                     P(0.13, 1.42, 0.0)], 9, "arm_{s}", "junctional",
       0.98, parent="aortic_arch")
vessel("axillary_artery_{s}", "Axillary artery", A, "axilla", [P(0.13, 1.42, 0.0), P(0.18, 1.36, -0.005)], 7,
       "arm_{s}", "junctional", 0.97, parent="subclavian_artery_{s}")
vessel("brachial_artery_{s}", "Brachial artery", A, "upper_arm", [P(0.18, 1.36, -0.005), P(0.195, 1.24, 0.005),
                                                                  P(0.22, 1.11, 0.01)], 4.5, "arm_{s}", "yes", 0.95,
       parent="axillary_artery_{s}")
vessel("deep_brachial_artery_{s}", "Deep brachial artery", A, "upper_arm", [P(0.19, 1.33, -0.01), P(0.215, 1.22, -0.03)],
       2.5, "arm_{s}", "yes", 0.9, parent="brachial_artery_{s}")
vessel("radial_artery_{s}", "Radial artery", A, "forearm", [P(0.23, 1.095, 0.015), P(0.258, 0.97, 0.02),
                                                            P(0.275, 0.855, 0.025)], 2.8, "arm_{s}", "yes", 0.9,
       parent="brachial_artery_{s}")
vessel("ulnar_artery_{s}", "Ulnar artery", A, "forearm", [P(0.225, 1.095, 0.012), P(0.232, 0.97, 0.018),
                                                          P(0.245, 0.855, 0.022)], 2.8, "arm_{s}", "yes", 0.9,
       parent="brachial_artery_{s}")
vessel("palmar_arches_{s}", "Palmar arches", A, "hand", [P(0.245, 0.80, 0.022), P(0.28, 0.80, 0.025)], 1.8, "arm_{s}",
       "yes", 0.85, parent="ulnar_artery_{s}")
vessel("lad", "Left anterior descending artery", A, "chest", [P(0.02, 1.30, 0.07), P(0.04, 1.23, 0.085)], 3.5,
       "coronary", "no", 0.95, side="mid")
vessel("lcx", "Left circumflex artery", A, "chest", [P(0.03, 1.30, 0.05), P(0.07, 1.27, 0.02)], 3.0, "coronary", "no",
       0.95, side="mid")
vessel("rca", "Right coronary artery", A, "chest", [P(-0.01, 1.30, 0.07), P(-0.04, 1.25, 0.05)], 3.5, "coronary", "no",
       0.95, side="mid")
vessel("intercostal_arteries_{s}", "Intercostal arteries (grouped)", A, "chest",
       [P(0.03, 1.35, -0.07), P(0.13, 1.30, -0.02), P(0.12, 1.26, 0.06)], 1.8, "trunk", "no", 0.9)
vessel("internal_thoracic_{s}", "Internal thoracic artery", A, "chest", [P(0.025, 1.42, 0.07), P(0.03, 1.25, 0.095)],
       2.5, "trunk", "no", 0.92)
vessel("celiac_trunk", "Celiac trunk", A, "abdomen", [P(0.01, 1.14, -0.015), P(0.01, 1.14, 0.01)], 7, "splanchnic",
       "no", 0.98, side="mid")
vessel("splenic_artery", "Splenic artery", A, "abdomen", [P(0.01, 1.14, 0.01), P(0.06, 1.145, -0.02),
                                                         P(0.1, 1.16, -0.05)], 5, "splanchnic", "no", 0.95, side="mid")
vessel("hepatic_artery", "Common hepatic artery", A, "abdomen", [P(0.01, 1.14, 0.01), P(-0.04, 1.15, 0.01)], 4.5,
       "splanchnic", "no", 0.95, side="mid")
vessel("sma", "Superior mesenteric artery", A, "abdomen", [P(0.01, 1.12, -0.01), P(0.005, 1.08, 0.03),
                                                         P(-0.01, 1.02, 0.05)], 6, "splanchnic", "no", 0.97, side="mid")
vessel("ima", "Inferior mesenteric artery", A, "abdomen", [P(0.008, 1.04, -0.005), P(0.04, 0.99, 0.02)], 3.5,
       "splanchnic", "no", 0.95, side="mid")
vessel("renal_artery_{s}", "Renal artery", A, "abdomen", [P(0.012, 1.10, -0.025), P(0.055, 1.10, -0.045)], 5.5,
       "renal", "no", 0.97)
vessel("common_iliac_artery_{s}", "Common iliac artery", A, "pelvis", [P(0.004, 1.01, -0.005), P(0.04, 0.97, -0.01)],
       10, "leg_{s}", "no", 0.97, parent="abdominal_aorta_infrarenal")
vessel("internal_iliac_artery_{s}", "Internal iliac artery", A, "pelvis", [P(0.04, 0.97, -0.01), P(0.05, 0.92, -0.05)],
       6, "trunk", "no", 0.95)
vessel("external_iliac_artery_{s}", "External iliac artery", A, "pelvis", [P(0.04, 0.97, -0.01), P(0.075, 0.915, 0.035)],
       8, "leg_{s}", "junctional", 0.96, parent="common_iliac_artery_{s}")
vessel("gluteal_arteries_{s}", "Gluteal arteries", A, "buttock", [P(0.05, 0.92, -0.05), P(0.09, 0.93, -0.09)], 3.5,
       "trunk", "junctional", 0.9)
vessel("common_femoral_artery_{s}", "Common femoral artery", A, "groin",
       [P(0.075, 0.915, 0.035), P(0.085, 0.86, 0.055)], 8, "leg_{s}", "junctional", 0.95,
       parent="external_iliac_artery_{s}")
vessel("profunda_femoris_{s}", "Profunda femoris artery", A, "thigh", [P(0.087, 0.85, 0.045), P(0.115, 0.76, 0.005),
                                                                      P(0.12, 0.66, -0.01)], 5.5, "leg_{s}", "yes", 0.93,
       parent="common_femoral_artery_{s}")
vessel("superficial_femoral_artery_{s}", "Superficial femoral artery", A, "thigh",
       [P(0.085, 0.86, 0.055), P(0.075, 0.74, 0.04), P(0.075, 0.62, 0.01), P(0.09, 0.55, -0.035)], 6.5, "leg_{s}",
       "yes", 0.94, parent="common_femoral_artery_{s}")
vessel("popliteal_artery_{s}", "Popliteal artery", A, "knee", [P(0.09, 0.55, -0.035), P(0.1, 0.49, -0.04),
                                                               P(0.1, 0.445, -0.035)], 5.5, "leg_{s}", "yes", 0.92,
       parent="superficial_femoral_artery_{s}")
vessel("anterior_tibial_artery_{s}", "Anterior tibial artery", A, "leg", [P(0.11, 0.44, -0.01), P(0.11, 0.25, 0.02),
                                                                          P(0.098, 0.1, 0.03)], 3, "leg_{s}", "yes",
       0.88, parent="popliteal_artery_{s}")
vessel("posterior_tibial_artery_{s}", "Posterior tibial artery", A, "leg", [P(0.095, 0.44, -0.03), P(0.085, 0.25, -0.03),
                                                                            P(0.07, 0.09, -0.015)], 3, "leg_{s}", "yes",
       0.88, parent="popliteal_artery_{s}")
vessel("peroneal_artery_{s}", "Peroneal artery", A, "leg", [P(0.105, 0.41, -0.03), P(0.115, 0.15, -0.025)], 2.5,
       "leg_{s}", "yes", 0.86, parent="posterior_tibial_artery_{s}")
vessel("dorsalis_pedis_{s}", "Dorsalis pedis artery", A, "foot", [(0.085, 0.07, 0.09), (0.075, 0.045, 0.14)], 2,
       "leg_{s}", "yes", 0.82, parent="anterior_tibial_artery_{s}")
vessel("pulmonary_trunk", "Pulmonary trunk", A, "chest", [P(0.0, 1.27, 0.05), P(0.01, 1.32, 0.03)], 28, "pulm_art",
       "no", side="mid")
vessel("pulmonary_artery_{s}", "Pulmonary artery", A, "chest", [P(0.01, 1.32, 0.03), P(0.06, 1.32, 0.0)], 20,
       "pulm_art", "no")
# veins
vessel("svc", "Superior vena cava", V, "chest", [P(-0.02, 1.40, 0.02), P(-0.02, 1.30, 0.025)], 20, "svc", "no",
       side="mid")
vessel("ivc_suprarenal", "Inferior vena cava (suprarenal)", V, "abdomen", [P(-0.02, 1.10, -0.015), P(-0.02, 1.17, -0.01)],
       24, "ivc_abd", "no", side="mid")
vessel("ivc_infrarenal", "Inferior vena cava (infrarenal)", V, "abdomen", [P(-0.015, 1.01, 0.0), P(-0.02, 1.10, -0.015)],
       22, "ivc_abd", "no", side="mid")
vessel("ivc_hepatic", "Inferior vena cava (hepatic segment)", V, "abdomen", [P(-0.02, 1.17, -0.01), P(-0.02, 1.24, 0.0)],
       25, "ivc_thor", "no", side="mid")
vessel("brachiocephalic_vein_{s}", "Brachiocephalic vein", V, "chest", [P(0.03, 1.42, 0.03), P(-0.02, 1.40, 0.02)],
       14, "svc", "no")
vessel("internal_jugular_{s}", "Internal jugular vein", V, "neck", [P(0.035, 1.57, -0.005), P(0.035, 1.49, 0.03),
                                                                    P(0.03, 1.42, 0.03)], 12, "brain", "yes")
vessel("external_jugular_{s}", "External jugular vein", V, "neck", [P(0.05, 1.56, 0.01), P(0.055, 1.44, 0.03)], 5,
       "brain", "yes")
vessel("subclavian_vein_{s}", "Subclavian vein", V, "shoulder", [P(0.13, 1.415, 0.005), P(0.03, 1.415, 0.03)], 10,
       "arm_{s}", "junctional")
vessel("axillary_vein_{s}", "Axillary vein", V, "axilla", [P(0.18, 1.355, 0.0), P(0.13, 1.415, 0.005)], 9, "arm_{s}",
       "junctional")
vessel("cephalic_vein_{s}", "Cephalic vein", V, "upper_arm", [P(0.28, 0.86, 0.03), P(0.26, 1.10, 0.03),
                                                              P(0.225, 1.30, 0.03), P(0.16, 1.43, 0.03)], 4, "arm_{s}",
       "yes")
vessel("basilic_vein_{s}", "Basilic vein", V, "forearm", [P(0.24, 0.86, 0.02), P(0.215, 1.10, 0.01),
                                                          P(0.19, 1.25, -0.0)], 4, "arm_{s}", "yes")
vessel("femoral_vein_{s}", "Femoral vein", V, "thigh", [P(0.07, 0.62, 0.0), P(0.068, 0.74, 0.035), P(0.072, 0.86, 0.05),
                                                        P(0.06, 0.915, 0.035)], 10, "leg_{s}", "junctional")
vessel("great_saphenous_{s}", "Great saphenous vein", V, "leg", [(0.07, 0.08, 0.07), P(0.065, 0.3, 0.0),
                                                                  P(0.06, 0.5, -0.02), P(0.05, 0.75, 0.04),
                                                                  P(0.065, 0.88, 0.06)], 4, "leg_{s}", "yes")
vessel("popliteal_vein_{s}", "Popliteal vein", V, "knee", [P(0.1, 0.445, -0.042), P(0.098, 0.55, -0.04)], 8, "leg_{s}",
       "yes")
vessel("iliac_vein_{s}", "Iliac veins", V, "pelvis", [P(0.06, 0.915, 0.03), P(0.035, 0.97, -0.015), P(-0.015, 1.01, 0.0)],
       13, "ivc_abd", "no")
vessel("renal_vein_{s}", "Renal vein", V, "abdomen", [P(0.055, 1.105, -0.04), P(-0.018, 1.105, -0.015)], 8, "renal", "no")
vessel("hepatic_veins", "Hepatic veins", V, "abdomen", [P(-0.06, 1.2, 0.0), P(-0.02, 1.225, 0.0)], 10, "splanchnic", "no",
       side="mid")
vessel("portal_vein", "Portal vein", V, "abdomen", [P(-0.005, 1.12, 0.0), P(-0.04, 1.155, 0.005)], 12, "splanchnic", "no",
       side="mid")
vessel("pulmonary_veins_{s}", "Pulmonary veins (grouped)", V, "chest", [P(0.07, 1.28, -0.01), P(0.025, 1.285, -0.005)],
       12, "pulm_ven", "no")
vessel("dural_sinuses", "Dural venous sinuses (grouped)", V, "head", [P(0.0, 1.74, 0.0), P(0.0, 1.70, -0.08),
                                                                      P(0.05, 1.63, -0.07), P(0.045, 1.58, -0.03)], 7,
       "brain", "no", side="mid")
vessel("vertebral_venous_plexus", "Vertebral venous plexus (grouped)", V, "spine", [P(0.0, 1.45, -0.045),
                                                                                  P(0.0, 1.10, -0.04)], 4, "trunk", "no",
       side="mid")

# ================================================================================= NERVES
def nerve(id, name, ntype, region, pts, r=0.003, limb="", motor=(), sensory=(), auto=False, side="both", pain=0.8,
          parent=""):
    add(id, name, "nerve", region, chain(pts, r), side=side, tissue="nerve", pain=pain, perf="",
        nerve_type=ntype, motor_targets=list(motor), sensory_region=list(sensory), autonomic=auto, limb=limb,
        parent=parent)


nerve("cn1_{s}", "Olfactory nerve (CN I)", "cranial", "head", [P(0.008, 1.63, 0.05), P(0.01, 1.63, 0.03)], 0.002)
nerve("cn2_{s}", "Optic nerve (CN II)", "cranial", "head", [P(0.032, 1.635, 0.063), P(0.012, 1.62, 0.025)], 0.002)
nerve("cn3_{s}", "Oculomotor nerve (CN III)", "cranial", "head", [P(0.006, 1.605, -0.005), P(0.028, 1.625, 0.045)], 0.0015)
nerve("cn4_{s}", "Trochlear nerve (CN IV)", "cranial", "head", [P(0.008, 1.60, -0.02), P(0.03, 1.627, 0.045)], 0.001)
nerve("cn5_{s}", "Trigeminal nerve (CN V)", "cranial", "head", [P(0.015, 1.59, -0.01), P(0.045, 1.60, 0.04)], 0.002)
nerve("cn6_{s}", "Abducens nerve (CN VI)", "cranial", "head", [P(0.006, 1.585, -0.015), P(0.035, 1.625, 0.045)], 0.001)
nerve("cn7_{s}", "Facial nerve (CN VII)", "cranial", "face", [P(0.02, 1.582, -0.015), P(0.06, 1.58, 0.01),
                                                              P(0.055, 1.57, 0.05)], 0.0015)
nerve("cn8_{s}", "Vestibulocochlear nerve (CN VIII)", "cranial", "head", [P(0.02, 1.583, -0.02), P(0.055, 1.62, -0.0)],
      0.0015)
nerve("cn9_{s}", "Glossopharyngeal nerve (CN IX)", "cranial", "neck", [P(0.015, 1.565, -0.02), P(0.025, 1.53, 0.02)], 0.001)
nerve("vagus_{s}", "Vagus nerve (CN X)", "cranial", "neck", [P(0.015, 1.565, -0.025), P(0.03, 1.49, 0.02),
                                                             P(0.02, 1.38, 0.0), P(0.015, 1.2, -0.02)], 0.002, auto=True)
nerve("cn11_{s}", "Accessory nerve (CN XI)", "cranial", "neck", [P(0.02, 1.56, -0.03), P(0.06, 1.48, -0.04)], 0.0015)
nerve("cn12_{s}", "Hypoglossal nerve (CN XII)", "cranial", "neck", [P(0.015, 1.565, -0.03), P(0.025, 1.525, 0.04)], 0.0015)
# spinal cord segments C1-S5 (cord ends ~L1-L2)
CORD = []
for i in range(8):
    CORD.append("C%d" % (i + 1))
for i in range(12):
    CORD.append("T%d" % (i + 1))
for i in range(5):
    CORD.append("L%d" % (i + 1))
for i in range(5):
    CORD.append("S%d" % (i + 1))
y_top, y_bot = 1.575, 1.095
for idx, lv in enumerate(CORD):
    # cervical segments map ~1:1, thoracic compress, lumbosacral in conus
    f0 = idx / len(CORD)
    f1 = (idx + 1) / len(CORD)
    # nonlinear: lumbosacral segments packed into last 8% of cord length
    def yf(f):
        if f <= 20.0 / 30.0:
            return y_top - (y_top - 1.16) * (f / (20.0 / 30.0))
        return 1.16 - (1.16 - y_bot) * ((f - 20.0 / 30.0) / (10.0 / 30.0))
    ya, yb = yf(f0), yf(f1)
    def zc(y):
        # follow vertebral column posterior wall
        best = None
        for lvv in VERT_Y:
            if best is None or abs(VERT_Y[lvv] - y) < abs(VERT_Y[best] - y):
                best = lvv
        return VERT_Z[best] - BODY_R[best[0]] - 0.012
    add("cord_" + lv, "Spinal cord segment " + lv, "spinal_segment", "spine",
        [cap(P(0.0, ya, zc(ya)), P(0.0, yb, zc(yb)), 0.0055)], side="mid", tissue="nerve", pain=1.0,
        perf="trunk", level=lv, level_index=idx)
nerve("roots_cervical_{s}", "Cervical nerve roots (grouped)", "spinal_root", "neck", [P(0.01, 1.54, -0.04), P(0.04, 1.48, -0.03)], 0.003)
nerve("roots_thoracic_{s}", "Thoracic nerve roots (grouped)", "spinal_root", "spine", [P(0.012, 1.43, -0.075), P(0.015, 1.15, -0.07)], 0.002)
nerve("roots_lumbosacral_{s}", "Lumbosacral roots / cauda equina (grouped)", "spinal_root", "spine",
      [P(0.006, 1.09, -0.07), P(0.01, 0.95, -0.075)], 0.004)
nerve("phrenic_{s}", "Phrenic nerve (C3-C5)", "peripheral", "neck", [P(0.035, 1.51, -0.01), P(0.04, 1.42, 0.02),
                                                                     P(0.055, 1.30, 0.04), P(0.07, 1.22, 0.02)], 0.0015,
      motor=["diaphragm"])
nerve("brachial_plexus_{s}", "Brachial plexus (trunks grouped)", "plexus", "axilla", [P(0.04, 1.48, -0.02), P(0.12, 1.42, -0.005),
                                                                                      P(0.17, 1.37, -0.005)], 0.006,
      limb="arm_{s}", motor=["arm_{s}"], sensory=["upper_arm_{s}", "forearm_{s}", "hand_{s}"])
nerve("median_{s}", "Median nerve", "peripheral", "upper_arm", [P(0.18, 1.36, 0.0), P(0.2, 1.24, 0.01), P(0.225, 1.11, 0.012),
                                                                P(0.255, 0.97, 0.02), P(0.262, 0.84, 0.024)], 0.003,
      limb="arm_{s}", motor=["thumb_{s}", "grip_{s}"], sensory=["hand_{s}"])
nerve("ulnar_{s}", "Ulnar nerve", "peripheral", "upper_arm", [P(0.175, 1.36, -0.01), P(0.195, 1.2, -0.03), P(0.205, 1.115, -0.035),
                                                              P(0.23, 0.97, 0.012), P(0.243, 0.84, 0.02)], 0.003,
      limb="arm_{s}", motor=["intrinsics_{s}"], sensory=["hand_{s}"])
nerve("radial_{s}", "Radial nerve", "peripheral", "upper_arm", [P(0.18, 1.36, -0.015), P(0.205, 1.25, -0.03),
                                                                P(0.24, 1.13, -0.005), P(0.25, 1.05, 0.005),
                                                                P(0.27, 0.86, 0.01)], 0.003,
      limb="arm_{s}", motor=["wrist_ext_{s}"], sensory=["forearm_{s}", "hand_{s}"])
nerve("musculocutaneous_{s}", "Musculocutaneous nerve", "peripheral", "upper_arm", [P(0.18, 1.35, 0.005), P(0.21, 1.2, 0.02)],
      0.0025, limb="arm_{s}", motor=["elbow_flex_{s}"], sensory=["forearm_{s}"])
nerve("axillary_nerve_{s}", "Axillary nerve", "peripheral", "shoulder", [P(0.17, 1.37, -0.02), P(0.2, 1.36, -0.03)], 0.0025,
      limb="arm_{s}", motor=["shoulder_abd_{s}"], sensory=["upper_arm_{s}"])
nerve("long_thoracic_{s}", "Long thoracic nerve", "peripheral", "chest", [P(0.06, 1.45, -0.03), P(0.13, 1.28, -0.03)], 0.0015,
      limb="arm_{s}", motor=["scapula_{s}"])
nerve("femoral_nerve_{s}", "Femoral nerve", "peripheral", "groin", [P(0.06, 1.0, -0.02), P(0.09, 0.915, 0.035),
                                                                    P(0.1, 0.84, 0.045)], 0.004, limb="leg_{s}",
      motor=["knee_ext_{s}"], sensory=["thigh_{s}"])
nerve("obturator_{s}", "Obturator nerve", "peripheral", "pelvis", [P(0.04, 0.97, -0.02), P(0.06, 0.89, 0.02), P(0.08, 0.8, 0.02)],
      0.003, limb="leg_{s}", motor=["adductors_{s}"], sensory=["thigh_{s}"])
nerve("sciatic_{s}", "Sciatic nerve", "peripheral", "thigh", [P(0.06, 0.93, -0.075), P(0.11, 0.86, -0.06),
                                                              P(0.11, 0.70, -0.05), P(0.1, 0.56, -0.04)], 0.0055,
      limb="leg_{s}", motor=["knee_flex_{s}", "foot_{s}"], sensory=["leg_{s}", "foot_{s}"])
nerve("tibial_nerve_{s}", "Tibial nerve", "peripheral", "leg", [P(0.1, 0.56, -0.045), P(0.095, 0.44, -0.045),
                                                                P(0.08, 0.25, -0.035), P(0.068, 0.09, -0.02)], 0.003,
      limb="leg_{s}", motor=["plantarflex_{s}"], sensory=["foot_{s}"])
nerve("common_peroneal_{s}", "Common peroneal nerve", "peripheral", "knee", [P(0.11, 0.56, -0.04), P(0.135, 0.47, -0.025),
                                                                             P(0.13, 0.43, 0.0), P(0.115, 0.25, 0.02)],
      0.0025, limb="leg_{s}", motor=["dorsiflex_{s}"], sensory=["leg_{s}", "foot_{s}"])
nerve("sural_{s}", "Sural nerve (grouped)", "peripheral", "leg", [P(0.1, 0.4, -0.06), P(0.11, 0.1, -0.03)], 0.0015,
      limb="leg_{s}", sensory=["foot_{s}"])
nerve("cervical_sympathetic_chain_{s}", "Cervical sympathetic chain", "sympathetic_chain", "neck",
      [P(0.022, 1.56, -0.012), P(0.024, 1.45, -0.02)], 0.0015, auto=True)

# ================================================================================= ORGANS
def organ(id, name, otype, region, shapes, bleeds="peritoneal", vul=1.0, perf="splanchnic", pain=0.5,
          tissue="organ_inelastic", side="mid"):
    add(id, name, "organ", region, shapes, side=side, tissue=tissue, pain=pain, perf=perf,
        organ_type=otype, bleeds_into=bleeds, vulnerability=vul)


organ("larynx", "Larynx", "airway", "neck", ball(P(0.0, 1.495, 0.045), 0.02), bleeds="airway", perf="trunk",
      tissue="cartilage", pain=0.8)
organ("trachea", "Trachea", "airway", "neck", chain([P(0.0, 1.475, 0.035), P(0.0, 1.40, 0.02), P(0.0, 1.33, 0.0)], 0.011),
      bleeds="airway", perf="trunk", tissue="cartilage", pain=0.7)
organ("main_bronchus_{s}", "Main bronchus", "airway", "chest", chain([P(0.0, 1.33, 0.0), P(0.045, 1.30, -0.01)], 0.008),
      bleeds="pleural_{s}", perf="trunk", tissue="cartilage", side="both")
organ("thyroid", "Thyroid gland", "gland", "neck", chain([P(-0.02, 1.465, 0.04), P(0.02, 1.465, 0.04)], 0.012),
      bleeds="tissue:neck", perf="trunk")
# lungs (5 lobes)
organ("lung_upper_lobe_L", "Left upper lobe", "lung", "chest",
      chain([P(0.06, 1.41, 0.0), P(0.09, 1.31, 0.02)], 0.055) + chain([P(0.10, 1.30, 0.03), P(0.11, 1.24, 0.05)], 0.035),
      bleeds="pleural_L", perf="trunk", tissue="lung", side="L", pain=0.3)
organ("lung_lower_lobe_L", "Left lower lobe", "lung", "chest",
      chain([P(0.085, 1.33, -0.06), P(0.1, 1.20, -0.04)], 0.06), bleeds="pleural_L", perf="trunk", tissue="lung",
      side="L", pain=0.3)
organ("lung_upper_lobe_R", "Right upper lobe", "lung", "chest",
      chain([P(-0.06, 1.41, 0.0), P(-0.09, 1.32, 0.01)], 0.055), bleeds="pleural_R", perf="trunk", tissue="lung",
      side="R", pain=0.3)
organ("lung_middle_lobe_R", "Right middle lobe", "lung", "chest",
      chain([P(-0.07, 1.27, 0.055), P(-0.11, 1.25, 0.04)], 0.04), bleeds="pleural_R", perf="trunk", tissue="lung",
      side="R", pain=0.3)
organ("lung_lower_lobe_R", "Right lower lobe", "lung", "chest",
      chain([P(-0.085, 1.33, -0.06), P(-0.1, 1.20, -0.04)], 0.062), bleeds="pleural_R", perf="trunk", tissue="lung",
      side="R", pain=0.3)
organ("heart", "Heart", "heart", "chest", chain([P(-0.025, 1.31, 0.03), P(0.045, 1.235, 0.055)], 0.048),
      bleeds="pericardial", perf="coronary", tissue="muscle", pain=0.6)
organ("pericardium", "Pericardium", "pericardium", "chest", chain([P(-0.025, 1.31, 0.03), P(0.045, 1.235, 0.055)], 0.054),
      bleeds="pericardial", perf="coronary", tissue="soft", pain=0.6)
organ("diaphragm", "Diaphragm", "muscle", "abdomen", chain([P(-0.13, 1.19, 0.0), P(-0.05, 1.215, 0.02), P(0.05, 1.21, 0.02),
                                                           P(0.13, 1.18, 0.0)], 0.012),
      bleeds="peritoneal", perf="trunk", tissue="muscle", pain=0.5)
organ("liver", "Liver", "liver", "abdomen", chain([P(-0.11, 1.19, 0.0), P(-0.04, 1.18, 0.02), P(0.03, 1.17, 0.04)], 0.06) +
      ball(P(-0.09, 1.14, 0.0), 0.05), bleeds="peritoneal", vul=1.15, pain=0.4)
organ("spleen", "Spleen", "spleen", "abdomen", chain([P(0.11, 1.19, -0.06), P(0.12, 1.14, -0.035)], 0.035),
      bleeds="peritoneal", vul=1.2, pain=0.4)
organ("kidney_L", "Left kidney", "kidney", "abdomen", chain([P(0.06, 1.14, -0.065), P(0.065, 1.07, -0.06)], 0.03),
      bleeds="retroperitoneal", vul=1.2, perf="renal", side="L", pain=0.5)
organ("kidney_R", "Right kidney", "kidney", "abdomen", chain([P(-0.06, 1.12, -0.065), P(-0.065, 1.05, -0.06)], 0.03),
      bleeds="retroperitoneal", vul=1.2, perf="renal", side="R", pain=0.5)
organ("pancreas", "Pancreas", "pancreas", "abdomen", chain([P(-0.03, 1.12, -0.01), P(0.03, 1.13, -0.025), P(0.09, 1.145, -0.04)],
                                                             0.018), bleeds="retroperitoneal", vul=1.1, pain=0.6)
organ("stomach", "Stomach", "stomach", "abdomen", chain([P(0.03, 1.19, 0.03), P(0.08, 1.16, 0.04), P(0.03, 1.12, 0.06)], 0.04),
      bleeds="peritoneal", tissue="bowel", pain=0.5)
organ("small_bowel", "Small bowel", "bowel", "abdomen", chain([P(-0.06, 1.06, 0.05), P(0.06, 1.06, 0.06)], 0.05) +
      chain([P(-0.06, 0.99, 0.05), P(0.05, 0.99, 0.06)], 0.045), bleeds="peritoneal", tissue="bowel", pain=0.5)
organ("colon", "Colon", "bowel", "abdomen", chain([P(-0.11, 0.98, 0.02), P(-0.11, 1.10, 0.02), P(0.0, 1.11, 0.07),
                                                    P(0.11, 1.10, 0.0), P(0.1, 0.98, 0.0), P(0.03, 0.92, -0.04)], 0.025),
      bleeds="peritoneal", tissue="bowel", pain=0.5)
organ("bladder", "Bladder", "bladder", "pelvis", ball(P(0.0, 0.915, 0.05), 0.035), bleeds="peritoneal", tissue="bowel",
      perf="trunk", pain=0.5)
organ("pelvic_venous_plexus", "Pelvic venous plexus", "vascular", "pelvis", chain([P(-0.04, 0.93, -0.03), P(0.04, 0.93, -0.03)], 0.02),
      bleeds="pelvic", perf="trunk", tissue="soft", pain=0.2)

# ========================================================================= BRAIN + EYES
BR = [("brain_cortex_L", "Left cerebral cortex", chain([P(0.04, 1.69, 0.04), P(0.045, 1.67, -0.05)], 0.045)),
      ("brain_cortex_R", "Right cerebral cortex", chain([P(-0.04, 1.69, 0.04), P(-0.045, 1.67, -0.05)], 0.045)),
      ("brain_subcortical_L", "Left internal capsule / basal ganglia", chain([P(0.02, 1.64, 0.02), P(0.025, 1.635, -0.01)], 0.012)),
      ("brain_subcortical_R", "Right internal capsule / basal ganglia", chain([P(-0.02, 1.64, 0.02), P(-0.025, 1.635, -0.01)], 0.012)),
      ("brain_diencephalon", "Diencephalon (thalamus, hypothalamus)", chain([P(0.0, 1.63, 0.005), P(0.0, 1.625, -0.015)], 0.013)),
      ("brain_midbrain", "Midbrain", ball(P(0.0, 1.607, -0.015), 0.011)),
      ("brain_pons_upper", "Upper pons", ball(P(0.0, 1.593, -0.012), 0.011)),
      ("brain_pons_lower", "Lower pons", ball(P(0.0, 1.58, -0.015), 0.011)),
      ("brain_medulla", "Medulla oblongata", chain([P(0.0, 1.57, -0.02), P(0.0, 1.555, -0.025)], 0.009)),
      ("brain_cerebellum_L", "Left cerebellar hemisphere", ball(P(0.03, 1.575, -0.06), 0.028)),
      ("brain_cerebellum_R", "Right cerebellar hemisphere", ball(P(-0.03, 1.575, -0.06), 0.028))]
for i, (id, nm, shp) in enumerate(BR):
    add(id, nm, "brain_region", "head", shp, side="mid", tissue="brain", pain=0.0, perf="brain", region_index=i)
add("eye_L", "Left eye", "eye", "face", ball(P(0.032, 1.635, 0.072), 0.012), side="mid", tissue="eye", pain=1.0,
    perf="brain", eye_index=0)
add("eye_R", "Right eye", "eye", "face", ball(P(-0.032, 1.635, 0.072), 0.012), side="mid", tissue="eye", pain=1.0,
    perf="brain", eye_index=1)

# ==================================================================== MUSCLE COMPARTMENTS
def mc(id, name, region, shapes, limb, vol, nerves=(), perf=None):
    add(id, name, "muscle_compartment", region, shapes, tissue="muscle", pain=0.6,
        perf=perf or limb, limb=limb, volume_ml=vol, nerves=list(nerves))


mc("forearm_volar_{s}", "Forearm volar compartment", "forearm", chain([P(0.235, 1.07, 0.02), P(0.255, 0.88, 0.025)], 0.02),
   "arm_{s}", 250, ("median_{s}", "ulnar_{s}"))
mc("forearm_dorsal_{s}", "Forearm dorsal compartment", "forearm", chain([P(0.235, 1.07, -0.025), P(0.26, 0.88, -0.008)], 0.017),
   "arm_{s}", 180, ("radial_{s}",))
mc("forearm_mobile_wad_{s}", "Forearm mobile wad", "forearm", chain([P(0.26, 1.08, 0.0), P(0.275, 0.95, 0.01)], 0.014),
   "arm_{s}", 100, ("radial_{s}",))
mc("hand_compartments_{s}", "Hand compartments (grouped)", "hand", chain([P(0.25, 0.81, 0.02), P(0.27, 0.76, 0.025)], 0.015),
   "arm_{s}", 60, ("median_{s}", "ulnar_{s}"))
mc("upper_arm_anterior_{s}", "Upper arm anterior compartment", "upper_arm", chain([P(0.2, 1.36, 0.02), P(0.225, 1.14, 0.025)], 0.025),
   "arm_{s}", 350, ("musculocutaneous_{s}",))
mc("upper_arm_posterior_{s}", "Upper arm posterior compartment", "upper_arm", chain([P(0.2, 1.36, -0.04), P(0.225, 1.14, -0.045)], 0.025),
   "arm_{s}", 350, ("radial_{s}",))
mc("gluteal_{s}", "Gluteal compartment", "buttock", chain([P(0.07, 0.95, -0.09), P(0.12, 0.88, -0.08)], 0.045), "trunk", 900,
   ("sciatic_{s}",), perf="trunk")
mc("thigh_anterior_{s}", "Thigh anterior compartment", "thigh", chain([P(0.12, 0.84, 0.035), P(0.105, 0.56, 0.03)], 0.04),
   "leg_{s}", 1300, ("femoral_nerve_{s}",))
mc("thigh_posterior_{s}", "Thigh posterior compartment", "thigh", chain([P(0.115, 0.84, -0.05), P(0.105, 0.57, -0.045)], 0.038),
   "leg_{s}", 1000, ("sciatic_{s}",))
mc("thigh_medial_{s}", "Thigh medial compartment", "thigh", chain([P(0.075, 0.84, -0.005), P(0.08, 0.62, -0.01)], 0.03),
   "leg_{s}", 700, ("obturator_{s}",))
mc("leg_anterior_{s}", "Leg anterior compartment", "leg", chain([P(0.11, 0.44, 0.02), P(0.1, 0.15, 0.025)], 0.017),
   "leg_{s}", 250, ("common_peroneal_{s}",))
mc("leg_lateral_{s}", "Leg lateral compartment", "leg", chain([P(0.13, 0.43, -0.01), P(0.125, 0.15, -0.005)], 0.013),
   "leg_{s}", 120, ("common_peroneal_{s}",))
mc("leg_superficial_posterior_{s}", "Leg superficial posterior compartment", "leg",
   chain([P(0.1, 0.44, -0.065), P(0.095, 0.17, -0.045)], 0.028), "leg_{s}", 500, ("sural_{s}",))
mc("leg_deep_posterior_{s}", "Leg deep posterior compartment", "leg", chain([P(0.095, 0.43, -0.03), P(0.085, 0.15, -0.025)], 0.016),
   "leg_{s}", 200, ("tibial_nerve_{s}",))
mc("foot_compartments_{s}", "Foot compartments (grouped)", "foot", [cap((0.09, 0.02, 0.06), (0.09, 0.02, 0.15), 0.014)],
   "leg_{s}", 80, ("tibial_nerve_{s}",))

# ======================================================================= HULL + SKIN REGIONS
# Hull segments: smoothed capsule union of the placeholder body; each maps to skin regions.
HULL = [
    {"id": "head", "shapes": [cap(P(0.0, 1.60, 0.005), P(0.0, 1.665, -0.005), 0.095)], "front": "face", "back": "scalp",
     "split": "y", "split_y": 1.66, "upper": "scalp", "thermal": 0, "rig": "head"},
    {"id": "neck", "shapes": [cap(P(0.0, 1.46, -0.01), P(0.0, 1.55, 0.0), 0.06)], "front": "neck", "back": "neck",
     "thermal": 0, "rig": "neck"},
    {"id": "chest", "shapes": [cap(P(0.055, 1.25, -0.01), P(0.06, 1.36, -0.01), 0.11),
                               cap(P(-0.055, 1.25, -0.01), P(-0.06, 1.36, -0.01), 0.11),
                               cap(P(-0.16, 1.40, -0.015), P(0.16, 1.40, -0.015), 0.06)],
     "front": "chest", "back": "upper_back", "thermal": 1, "rig": "chest"},
    {"id": "abdomen", "shapes": [cap(P(0.05, 1.03, -0.005), P(0.05, 1.21, -0.005), 0.105),
                                 cap(P(-0.05, 1.03, -0.005), P(-0.05, 1.21, -0.005), 0.105)],
     "front": "abdomen", "back": "lower_back", "thermal": 1, "rig": "spine"},
    {"id": "pelvis", "shapes": [cap(P(0.07, 0.88, -0.01), P(0.065, 0.99, -0.01), 0.1),
                                cap(P(-0.07, 0.88, -0.01), P(-0.065, 0.99, -0.01), 0.1)],
     "front": "abdomen", "back": "buttocks", "bottom": "perineum", "thermal": 1, "rig": "hips"},
    {"id": "upper_arm_L", "shapes": [cap(P(0.195, 1.39, -0.01), P(0.225, 1.12, -0.015), 0.045)], "front": "upper_arm_L",
     "back": "upper_arm_L", "thermal": 2, "rig": "upper_arm_L"},
    {"id": "forearm_L", "shapes": [cap(P(0.235, 1.10, -0.005), P(0.262, 0.86, 0.012), 0.036)], "front": "forearm_L",
     "back": "forearm_L", "thermal": 2, "rig": "forearm_L"},
    {"id": "hand_L", "shapes": [cap(P(0.262, 0.83, 0.015), P(0.268, 0.7, 0.025), 0.028)], "front": "hand_L",
     "back": "hand_L", "thermal": 2, "rig": "hand_L"},
    {"id": "thigh_L", "shapes": [cap(P(0.105, 0.87, -0.01), P(0.1, 0.52, -0.005), 0.078)], "front": "thigh_L",
     "back": "thigh_L", "thermal": 4, "rig": "thigh_L"},
    {"id": "leg_L", "shapes": [cap(P(0.098, 0.48, -0.01), P(0.09, 0.11, 0.0), 0.052)], "front": "leg_L",
     "back": "leg_L", "thermal": 4, "rig": "shin_L"},
    {"id": "foot_L", "shapes": [[0.09, 0.035, 0.02, 0.095, 0.03, 0.19, 0.038]], "front": "foot_L", "back": "foot_L",
     "thermal": 4, "rig": "foot_L"},
]
for h in list(HULL):
    if h["id"].endswith("_L"):
        m = json.loads(json.dumps(h).replace("_L", "_R"))
        for s in m["shapes"]:
            s[0] = -s[0]
            s[3] = -s[3]
        m["thermal"] = h["thermal"] + 1
        HULL.append(m)

SKIN = [("scalp", "Scalp", 0.035, 0, "brain", "C2"), ("face", "Face", 0.035, 0, "brain", "C2"),
        ("neck", "Neck", 0.02, 0, "trunk", "C3"), ("chest", "Chest", 0.065, 1, "trunk", "T4"),
        ("abdomen", "Abdomen", 0.065, 1, "trunk", "T10"), ("upper_back", "Upper back", 0.065, 1, "trunk", "T4"),
        ("lower_back", "Lower back", 0.065, 1, "trunk", "T10"), ("buttocks", "Buttocks", 0.05, 1, "trunk", "S2"),
        ("perineum", "Perineum", 0.01, 1, "trunk", "S4")]
SKIN_SIDED = [("upper_arm", "Upper arm", 0.04, 2, "arm", "C5"), ("forearm", "Forearm", 0.03, 2, "arm", "C6"),
              ("hand", "Hand", 0.025, 2, "arm", "C7"), ("thigh", "Thigh", 0.095, 4, "leg", "L2"),
              ("leg", "Leg", 0.07, 4, "leg", "L4"), ("foot", "Foot", 0.035, 4, "leg", "S1")]
CORD_INDEX = {lv: i for i, lv in enumerate(CORD)}
for id, nm, frac, th, circ, lvl in SKIN:
    add("skin_" + id, nm + " skin", "skin", id, [], side="mid", tissue="skin", pain=0.8, perf=circ,
        tbsa_frac=frac, thermal_segment=th, circ_region=circ, cord_level_index=CORD_INDEX[lvl])
for id, nm, frac, th, circ, lvl in SKIN_SIDED:
    add("skin_" + id + "_{s}", nm + " skin", "skin", id + "_{s}", [], tissue="skin", pain=0.8, perf=circ + "_{s}",
        tbsa_frac=frac, thermal_segment=th, circ_region=circ + "_{s}", cord_level_index=CORD_INDEX[lvl])

# ============================================================================ AIM POINTS
AIM = {
    "head": [P(0.0, 1.66, 0.6), [0, 0, -1]],
    "head_side_L": [P(0.6, 1.64, 0.0), [-1, 0, 0]],
    "head_side_R": [P(-0.6, 1.64, 0.0), [1, 0, 0]],
    "temple_L": [P(0.6, 1.635, 0.02), [-1, 0, 0]],
    "temple_R": [P(-0.6, 1.635, 0.02), [1, 0, 0]],
    "face": [P(0.0, 1.60, 0.6), [0, 0, -1]],
    "neck": [P(0.02, 1.49, 0.6), [0, 0, -1]],
    "chest_L": [P(0.075, 1.30, 0.6), [0, 0, -1]],
    "chest_R": [P(-0.075, 1.30, 0.6), [0, 0, -1]],
    "chest_lateral_L": [P(0.6, 1.30, 0.0), [-1, 0, 0]],
    "chest_lateral_R": [P(-0.6, 1.30, 0.0), [1, 0, 0]],
    "heart": [P(0.03, 1.27, 0.6), [0, 0, -1]],
    "precordium": [P(0.03, 1.27, 0.6), [0, 0, -1]],
    "back_L": [P(0.07, 1.30, -0.6), [0, 0, 1]],
    "back_R": [P(-0.07, 1.30, -0.6), [0, 0, 1]],
    "abdomen": [P(0.0, 1.08, 0.6), [0, 0, -1]],
    "abdomen_RUQ": [P(-0.07, 1.16, 0.6), [0, 0, -1]],
    "abdomen_LUQ": [P(0.08, 1.16, 0.6), [0, 0, -1]],
    "lower_back_L": [P(0.06, 1.10, -0.6), [0, 0, 1]],
    "lower_back_R": [P(-0.06, 1.08, -0.6), [0, 0, 1]],
    "flank_L": [P(0.6, 1.10, -0.03), [-1, 0, 0]],
    "flank_R": [P(-0.6, 1.10, -0.03), [1, 0, 0]],
    "pelvis": [P(0.0, 0.93, 0.6), [0, 0, -1]],
    "groin_L": [P(0.083, 0.88, 0.6), [0, 0, -1]],
    "groin_R": [P(-0.083, 0.88, 0.6), [0, 0, -1]],
    "buttock_L": [P(0.09, 0.90, -0.6), [0, 0, 1]],
    "buttock_R": [P(-0.09, 0.90, -0.6), [0, 0, 1]],
    "shoulder_L": [P(0.17, 1.40, 0.6), [0, 0, -1]],
    "shoulder_R": [P(-0.17, 1.40, 0.6), [0, 0, -1]],
    "upper_arm_L": [P(0.6, 1.25, -0.01), [-1, 0, 0]],
    "upper_arm_R": [P(-0.6, 1.25, -0.01), [1, 0, 0]],
    "forearm_L": [P(0.25, 0.98, 0.6), [0, 0, -1]],
    "forearm_R": [P(-0.25, 0.98, 0.6), [0, 0, -1]],
    "hand_L": [P(0.265, 0.77, 0.6), [0, 0, -1]],
    "hand_R": [P(-0.265, 0.77, 0.6), [0, 0, -1]],
    "thigh_L": [P(0.10, 0.72, 0.6), [0, 0, -1]],
    "thigh_R": [P(-0.10, 0.72, 0.6), [0, 0, -1]],
    "thigh_medial_L": [P(0.076, 0.70, 0.6), [0, 0, -1]],
    "thigh_medial_R": [P(-0.076, 0.70, 0.6), [0, 0, -1]],
    "thigh_lateral_L": [P(0.6, 0.72, 0.0), [-1, 0, 0]],
    "thigh_lateral_R": [P(-0.6, 0.72, 0.0), [1, 0, 0]],
    "knee_L": [P(0.1, 0.50, -0.6), [0, 0, 1]],
    "knee_R": [P(-0.1, 0.50, -0.6), [0, 0, 1]],
    "leg_L": [P(0.1, 0.30, 0.6), [0, 0, -1]],
    "leg_R": [P(-0.1, 0.30, 0.6), [0, 0, -1]],
    "foot_L": [(0.09, 0.03, 0.6), [0, 0, -1]],
    "foot_R": [(-0.09, 0.03, 0.6), [0, 0, -1]],
}
AIM = {k: {"origin": [round(c, 4) for c in v[0]], "dir": v[1]} for k, v in AIM.items()}


def main():
    os.makedirs(OUT, exist_ok=True)
    meta = {"frame": "rest pose, 1.75 m reference, meters, Y up, +Z anterior, +X patient's left; origin between heels",
            "reference_height_m": 1.75, "mirror": "side 'both' entries are authored for the left side; the loader "
            "creates _L (as authored) and _R (x negated) copies, replacing '{s}' with L/R"}
    with open(os.path.join(OUT, "structures.json"), "w") as f:
        json.dump({"meta": meta, "structures": S}, f, indent=0, separators=(",", ":"))
    with open(os.path.join(OUT, "hull.json"), "w") as f:
        json.dump({"meta": meta, "segments": HULL}, f, indent=1)
    with open(os.path.join(OUT, "aim_points.json"), "w") as f:
        json.dump({"meta": meta, "points": AIM}, f, indent=1)
    nb = 0
    for s in S:
        if s["kind"] == "bone":
            nb += 2 if s["side"] == "both" else 1
    print("structures authored:", len(S), "bones (after mirroring):", nb)


if __name__ == "__main__":
    main()
