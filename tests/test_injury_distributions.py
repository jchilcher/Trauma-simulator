"""R15 (blast vs distance) and R16 (5 m feet-first falls) distribution checks."""
from traumasim.api import new_world, cmd
from traumasim.injury.apply import injure


def _fresh(data, seed, template="adult"):
    w = new_world(seed, data=data)
    w.submit(cmd("spawn", params={"template": template}))
    w.advance(0.01)
    return w, w.patients[1]


def severity(p):
    s = 0.0
    for st in p.body.structures.values():
        for d in st.damage:
            s += d.amount
    s += 5.0 * max(l.blast for l in p.resp.lungs)
    s += sum(b.hole_conductance for b in p.bleeds) * 20.0
    return s


def test_r15_blast_monotonic(data):
    dists = [2.0, 5.0, 10.0, 20.0]
    means = []
    lung = []
    for r in dists:
        tot = 0.0
        nl = 0
        N = 25
        for s in range(N):
            w, p = _fresh(data, 1000 + s)
            injure(w, p, {"mechanism": "blast", "kg": 2.0, "distance_m": r})
            tot += severity(p)
            nl += 1 if p.resp.lungs[0].blast > 0 else 0
        means.append(tot / N)
        lung.append(nl / N)
    for i in range(len(means) - 1):
        assert means[i] > means[i + 1], means
    assert lung[0] >= 0.5
    assert lung[2] == 0.0 and lung[3] == 0.0


def test_r16_fall_frequencies(data):
    N = 200
    cnt = {}
    for s in range(N):
        w, p = _fresh(data, s)
        injure(w, p, {"mechanism": "fall", "height_m": 5.0, "surface": "concrete", "orientation": "feet"})
        seen = set()
        for sid, st in p.body.structures.items():
            if st.kind == "bone" and st.fracture >= 2:
                if sid.startswith("calcaneus"):
                    seen.add("calcaneus")
                elif sid.startswith("tibia"):
                    seen.add("tibia")
                elif sid.startswith("vert_"):
                    seen.add("spine")
                elif sid.startswith("hip_bone") or sid == "sacrum":
                    seen.add("pelvis")
        for g in seen:
            cnt[g] = cnt.get(g, 0) + 1
    f = {k: v / N for k, v in cnt.items()}
    assert 0.25 <= f.get("calcaneus", 0) <= 0.75, f
    assert 0.10 <= f.get("tibia", 0) <= 0.50, f
    assert 0.08 <= f.get("spine", 0) <= 0.45, f
    assert 0.05 <= f.get("pelvis", 0) <= 0.40, f
