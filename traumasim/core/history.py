"""1 Hz trend history and periodic snapshots (for rewind)."""
from __future__ import annotations

from dataclasses import dataclass, field

HISTORY_VARS = ("hr", "sbp", "dbp", "map", "spo2", "rr", "etco2", "temp", "gcs", "icp",
                "cpp", "co", "lactate", "hb", "ph", "glucose", "bleed_ml_min", "blood_ml",
                "pain", "ica", "k", "pao2", "paco2")


@dataclass(slots=True)
class Series:
    t0: float = 0.0
    dt: float = 1.0
    values: dict[str, list[float]] = field(default_factory=dict)


@dataclass(slots=True)
class HistoryStore:
    series: dict[int, Series] = field(default_factory=dict)
    max_len: int = 21600
    last_t: dict[int, float] = field(default_factory=dict)

    def record(self, pid: int, t: float, row: dict) -> None:
        s = self.series.get(pid)
        if s is None:
            s = Series(t, 1.0, {})
            for k in HISTORY_VARS:
                s.values[k] = []
            self.series[pid] = s
        for k in HISTORY_VARS:
            lst = s.values[k]
            lst.append(float(row.get(k, 0.0)))
        n = len(s.values[HISTORY_VARS[0]])
        if n > self.max_len:
            cut = n - self.max_len
            for k in HISTORY_VARS:
                del s.values[k][0:cut]
            s.t0 += cut * s.dt
        self.last_t[pid] = t

    def get(self, pid: int, var: str, t_from: float, t_to: float) -> tuple[float, list[float]]:
        s = self.series.get(pid)
        if s is None or var not in s.values:
            return (t_from, [])
        lst = s.values[var]
        i0 = max(0, int((t_from - s.t0) / s.dt))
        i1 = min(len(lst), int((t_to - s.t0) / s.dt) + 1)
        return (s.t0 + i0 * s.dt, lst[i0:i1])

    def truncate_after(self, t: float) -> None:
        for pid in self.series:
            s = self.series[pid]
            keep = int((t - s.t0) / s.dt) + 1
            if keep < 0:
                keep = 0
            for k in s.values:
                del s.values[k][keep:]


@dataclass(slots=True)
class SnapshotStore:
    times: list[float] = field(default_factory=list)
    blobs: list[str] = field(default_factory=list)
    max_count: int = 360

    def add(self, t: float, blob: str) -> None:
        self.times.append(t)
        self.blobs.append(blob)
        if len(self.times) > self.max_count:
            del self.times[0]
            del self.blobs[0]

    def nearest_before(self, t: float) -> int:
        best = -1
        for i in range(len(self.times)):
            if self.times[i] <= t + 1e-9:
                best = i
        return best

    def truncate_after(self, t: float) -> None:
        while self.times and self.times[-1] > t + 1e-9:
            self.times.pop()
            self.blobs.pop()
