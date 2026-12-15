"""Causal explainer: key derived variables stored as named terms."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Term:
    name: str = ""
    value: float = 0.0
    unit: str = ""
    upstream: str = ""
    ref: str = ""


@dataclass(slots=True)
class ExplainEntry:
    var: str = ""
    value: float = 0.0
    unit: str = ""
    label: str = ""
    terms: list[Term] = field(default_factory=list)


@dataclass(slots=True)
class ExplainBuffer:
    enabled: bool = True
    entries: dict[str, ExplainEntry] = field(default_factory=dict)


def put(buf: ExplainBuffer, var: str, value: float, unit: str, label: str,
        terms: list[Term]) -> None:
    if not buf.enabled:
        return
    e = buf.entries.get(var)
    if e is None:
        e = ExplainEntry(var, value, unit, label, terms)
        buf.entries[var] = e
    else:
        e.value = value
        e.unit = unit
        e.label = label
        e.terms = terms


def _fmt(v: float, unit: str) -> str:
    if unit == "%":
        return "%d%%" % int(round(v * 100.0))
    if abs(v) >= 100.0:
        s = "%d" % int(round(v))
    elif abs(v) >= 10.0:
        s = "%.0f" % v
    else:
        s = "%.2f" % v
    if unit:
        return s + " " + unit
    return s


def describe(buf: ExplainBuffer, var: str) -> str:
    e = buf.entries.get(var)
    if e is None:
        return var
    label = e.label if e.label else var
    return label + " " + _fmt(e.value, e.unit)


def top_terms(buf: ExplainBuffer, var: str, n: int) -> list[Term]:
    e = buf.entries.get(var)
    out: list[Term] = []
    if e is None:
        return out
    ranked = list(e.terms)
    # selection sort by |value| descending (no lambdas in L1)
    for i in range(len(ranked)):
        best = i
        for j in range(i + 1, len(ranked)):
            if abs(ranked[j].value) > abs(ranked[best].value):
                best = j
        if best != i:
            tmp = ranked[i]
            ranked[i] = ranked[best]
            ranked[best] = tmp
    for i in range(min(n, len(ranked))):
        out.append(ranked[i])
    return out


def chain(buf: ExplainBuffer, var: str, max_depth: int) -> list[str]:
    """Follow the dominant upstream term up to max_depth levels."""
    out: list[str] = []
    cur = var
    seen: list[str] = []
    depth = 0
    while depth <= max_depth and cur != "" and cur not in seen:
        seen.append(cur)
        e = buf.entries.get(cur)
        if e is None:
            out.append(cur)
            break
        out.append(describe(buf, cur))
        tops = top_terms(buf, cur, 3)
        nxt = ""
        ref = ""
        for t in tops:
            if t.upstream != "" and nxt == "":
                nxt = t.upstream
            if t.ref != "" and ref == "":
                ref = t.ref
        if nxt == "" and ref != "":
            out.append(ref)
            break
        cur = nxt
        depth += 1
    return out
