"""Deterministic RNG: xoshiro128** on 32-bit words, seeded via splitmix32.

Portable by construction: only 32-bit masked integer arithmetic.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

MASK32 = 0xFFFFFFFF
INV_2_24 = 1.0 / 16777216.0
TWO_PI = 2.0 * math.pi


def _rotl(x: int, k: int) -> int:
    return ((x << k) | (x >> (32 - k))) & MASK32


@dataclass(slots=True)
class SplitMix32:
    state: int = 0

    def next_u32(self) -> int:
        self.state = (self.state + 0x9E3779B9) & MASK32
        z = self.state
        z = ((z ^ (z >> 16)) * 0x85EBCA6B) & MASK32
        z = ((z ^ (z >> 13)) * 0xC2B2AE35) & MASK32
        return (z ^ (z >> 16)) & MASK32


def mix_seed(a: int, b: int) -> int:
    """Combine two integers into a 32-bit seed (one splitmix32 round over a^b*k)."""
    sm = SplitMix32((a & MASK32) ^ ((b * 0x9E3779B1) & MASK32))
    return sm.next_u32()


def str_seed(text: str) -> int:
    """FNV-1a 32-bit hash of a string (portable, for stream naming)."""
    h = 0x811C9DC5
    data = text.encode("utf-8")
    for i in range(len(data)):
        h = ((h ^ data[i]) * 0x01000193) & MASK32
    return h


@dataclass(slots=True)
class Rng:
    s0: int = 1
    s1: int = 2
    s2: int = 3
    s3: int = 4

    @staticmethod
    def from_seed(seed: int) -> "Rng":
        sm = SplitMix32(seed & MASK32)
        r = Rng(sm.next_u32(), sm.next_u32(), sm.next_u32(), sm.next_u32())
        if (r.s0 | r.s1 | r.s2 | r.s3) == 0:
            r.s0 = 1
        return r

    def next_u32(self) -> int:
        s1 = self.s1
        result = (_rotl((s1 * 5) & MASK32, 7) * 9) & MASK32
        t = (s1 << 9) & MASK32
        self.s2 ^= self.s0
        self.s3 ^= s1
        self.s1 = s1 ^ self.s2
        self.s0 ^= self.s3
        self.s2 ^= t
        self.s3 = _rotl(self.s3, 11)
        return result

    def uniform(self) -> float:
        """Uniform in [0, 1) with 24-bit resolution (exact in float32)."""
        return (self.next_u32() >> 8) * INV_2_24

    def range(self, lo: float, hi: float) -> float:
        return lo + (hi - lo) * self.uniform()

    def randint(self, n: int) -> int:
        """Uniform integer in [0, n)."""
        if n <= 1:
            return 0
        return (self.next_u32() * n) >> 32

    def chance(self, p: float) -> bool:
        return self.uniform() < p

    def normal(self, mean: float = 0.0, sd: float = 1.0) -> float:
        u1 = self.uniform()
        u2 = self.uniform()
        if u1 < 1e-7:
            u1 = 1e-7
        z = math.sqrt(-2.0 * math.log(u1)) * math.cos(TWO_PI * u2)
        return mean + sd * z

    def bounded_normal(self, mean: float, sd: float, lo: float, hi: float) -> float:
        """Truncated normal by bounded resampling (max 8 tries), then clamp."""
        v = mean
        for _ in range(8):
            v = self.normal(mean, sd)
            if lo <= v <= hi:
                return v
        if v < lo:
            return lo
        if v > hi:
            return hi
        return v

    def poisson(self, lam: float) -> int:
        """Poisson sample; Knuth for small lambda, normal approximation above 30."""
        if lam <= 0.0:
            return 0
        if lam > 30.0:
            k = int(self.normal(lam, math.sqrt(lam)) + 0.5)
            return k if k > 0 else 0
        limit = math.exp(-lam)
        k = 0
        prod = self.uniform()
        while prod > limit and k < 200:
            k += 1
            prod *= self.uniform()
        return k

    def hazard(self, rate_per_s: float, dt: float) -> bool:
        """True with probability 1-exp(-rate*dt)."""
        if rate_per_s <= 0.0:
            return False
        return self.uniform() < 1.0 - math.exp(-rate_per_s * dt)


STREAM_INJURY = 1
STREAM_PHYSIO = 2
STREAM_PRESENT = 3
STREAM_INTERVENTION = 4


@dataclass(slots=True)
class PatientRNG:
    injury: Rng = field(default_factory=Rng)
    physio: Rng = field(default_factory=Rng)
    present: Rng = field(default_factory=Rng)
    intervention: Rng = field(default_factory=Rng)

    @staticmethod
    def create(world_seed: int, patient_id: int) -> "PatientRNG":
        base = mix_seed(world_seed, patient_id + 1)
        return PatientRNG(
            Rng.from_seed(mix_seed(base, STREAM_INJURY)),
            Rng.from_seed(mix_seed(base, STREAM_PHYSIO)),
            Rng.from_seed(mix_seed(base, STREAM_PRESENT)),
            Rng.from_seed(mix_seed(base, STREAM_INTERVENTION)),
        )
