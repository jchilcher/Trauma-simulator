"""Generic, deterministic (de)serialization of slotted dataclasses to plain dicts.

Fields named in a class-level STATIC or TRANSIENT tuple are skipped.
"""
from __future__ import annotations

import dataclasses
import typing
from enum import IntEnum

_HINTS: dict[type, list] = {}


def _hints(cls: type) -> list:
    h = _HINTS.get(cls)
    if h is not None:
        return h
    th = typing.get_type_hints(cls)
    skip = tuple(getattr(cls, "STATIC", ())) + tuple(getattr(cls, "TRANSIENT", ()))
    out = []
    for f in dataclasses.fields(cls):
        if f.name in skip:
            continue
        out.append((f.name, th[f.name]))
    _HINTS[cls] = out
    return out


def to_plain(obj):
    if obj is None or isinstance(obj, (bool, str)):
        return obj
    if isinstance(obj, IntEnum):
        return int(obj)
    if isinstance(obj, (int, float)):
        return obj
    if dataclasses.is_dataclass(obj):
        out = {}
        for name, _t in _hints(type(obj)):
            out[name] = to_plain(getattr(obj, name))
        return out
    if isinstance(obj, list):
        return [to_plain(v) for v in obj]
    if isinstance(obj, dict):
        out = {}
        for k in obj:
            out[str(k)] = to_plain(obj[k])
        return out
    if isinstance(obj, tuple):
        return [to_plain(v) for v in obj]
    raise TypeError("cannot serialize %r" % type(obj))


def from_plain(tp, data):
    if data is None:
        return None
    origin = typing.get_origin(tp)
    if origin is list:
        (et,) = typing.get_args(tp)
        return [from_plain(et, v) for v in data]
    if origin is dict:
        kt, vt = typing.get_args(tp)
        out = {}
        for k in data:
            kk = int(k) if kt is int else k
            out[kk] = from_plain(vt, data[k])
        return out
    if origin is typing.Union:
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        return from_plain(args[0], data)
    if tp is float:
        return float(data)
    if tp is int:
        return int(data)
    if tp is bool or tp is str:
        return data
    if tp is dict or tp is typing.Any or tp is object:
        return data
    if isinstance(tp, type) and issubclass(tp, IntEnum):
        return int(data)
    if dataclasses.is_dataclass(tp):
        obj = tp()
        fill(obj, data)
        return obj
    return data


def fill(obj, data: dict) -> None:
    for name, t in _hints(type(obj)):
        if name in data:
            setattr(obj, name, from_plain(t, data[name]))
