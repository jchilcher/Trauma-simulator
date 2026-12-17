from traumasim.core.rng import Rng, SplitMix32, PatientRNG

# Reference values from the C reference implementations (xoshiro128starstar.c by
# Blackman & Vigna; splitmix32 = Weyl step 0x9e3779b9 + murmur3 fmix32), compiled with gcc.


def test_splitmix32_vectors():
    s = SplitMix32(0)
    assert [s.next_u32() for _ in range(6)] == [
        2462723854, 1020716019, 454327756, 1275600319, 1215922603, 3678440605]
    s = SplitMix32(12345)
    assert [s.next_u32() for _ in range(6)] == [
        1200724404, 818072533, 996137225, 2397394836, 4079075752, 2274189806]


def test_xoshiro128ss_vectors():
    r = Rng(1, 2, 3, 4)
    assert [r.next_u32() for _ in range(8)] == [
        11520, 0, 5927040, 70819200, 2031721883, 1637235492, 1287239034, 3734860849]


def test_seeded_vectors():
    r = Rng.from_seed(42)
    assert [r.next_u32() for _ in range(8)] == [
        2837322924, 544945897, 479756282, 3500138142, 339756180, 113173290, 65323186,
        1112262688]


def test_distributions_bounded():
    r = Rng.from_seed(7)
    for _ in range(2000):
        u = r.uniform()
        assert 0.0 <= u < 1.0
        assert 0 <= r.randint(10) < 10
        v = r.bounded_normal(0.0, 1.0, -0.5, 0.5)
        assert -0.5 <= v <= 0.5
    m = sum(r.normal() for _ in range(4000)) / 4000.0
    assert abs(m) < 0.08
    lam = sum(r.poisson(3.0) for _ in range(3000)) / 3000.0
    assert abs(lam - 3.0) < 0.2


def test_streams_independent():
    a = PatientRNG.create(1, 1)
    b = PatientRNG.create(1, 2)
    xa = [a.injury.next_u32() for _ in range(4)]
    xb = [b.injury.next_u32() for _ in range(4)]
    xp = [a.physio.next_u32() for _ in range(4)]
    assert xa != xb and xa != xp
    c = PatientRNG.create(1, 1)
    assert [c.injury.next_u32() for _ in range(4)] == xa
