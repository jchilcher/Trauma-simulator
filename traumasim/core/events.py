"""Causal event log."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Event:
    t: float = 0.0
    patient_id: int = -1
    kind: str = ""
    severity: int = 0
    text: str = ""
    var: str = ""
    old: float = 0.0
    new: float = 0.0
    chain: list[str] = field(default_factory=list)
    refs: list[str] = field(default_factory=list)
    seq: int = 0


@dataclass(slots=True)
class EventLog:
    events: list[Event] = field(default_factory=list)
    seq: int = 0
    max_events: int = 20000

    def add(self, ev: Event) -> Event:
        self.seq += 1
        ev.seq = self.seq
        self.events.append(ev)
        if len(self.events) > self.max_events:
            del self.events[0:len(self.events) - self.max_events]
        return ev

    def since(self, seq: int) -> list[Event]:
        out: list[Event] = []
        for i in range(len(self.events) - 1, -1, -1):
            e = self.events[i]
            if e.seq <= seq:
                break
            out.append(e)
        out.reverse()
        return out
