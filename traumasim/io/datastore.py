"""Data loader (L3): reads data/*.json, validates against schemas/, builds Data."""
from __future__ import annotations

import json
import os

from traumasim.core.data import Data, CircIndex
from traumasim.io.validate import validate

_PKG_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def default_data_dir() -> str:
    env = os.environ.get("TRAUMASIM_DATA")
    if env:
        return env
    for cand in (os.path.join(_PKG_DIR, "data"), os.path.join(os.getcwd(), "data")):
        if os.path.isdir(cand):
            return cand
    raise FileNotFoundError("TraumaSim data directory not found")


def default_schema_dir() -> str:
    for cand in (os.path.join(_PKG_DIR, "schemas"), os.path.join(os.getcwd(), "schemas")):
        if os.path.isdir(cand):
            return cand
    return ""


class DataError(Exception):
    pass


def _load_json(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_tables(data_dir: str, schema_dir: str) -> dict[str, dict]:
    tables: dict[str, dict] = {}
    errors: list[str] = []
    for sub in sorted(os.listdir(data_dir)):
        sp = os.path.join(data_dir, sub)
        if not os.path.isdir(sp):
            continue
        for fn in sorted(os.listdir(sp)):
            if not fn.endswith(".json"):
                continue
            key = sub + "/" + fn[:-5]
            obj = _load_json(os.path.join(sp, fn))
            if schema_dir:
                sch_path = os.path.join(schema_dir, sub + "." + fn[:-5] + ".schema.json")
                if not os.path.exists(sch_path):
                    sch_path = os.path.join(schema_dir, sub + ".schema.json")
                if os.path.exists(sch_path):
                    errs = validate(obj, _load_json(sch_path))
                    for e in errs:
                        errors.append(key + ": " + e)
            tables[key] = obj
    if errors:
        raise DataError("data validation failed:\n" + "\n".join(errors[:50]))
    return tables


def build_circ_index(tab: dict) -> CircIndex:
    ci = CircIndex()
    comps = tab["compartments"]
    for i, c in enumerate(comps):
        ci.names.append(c["id"])
        ci.index[c["id"]] = i
        ci.c.append(float(c["c_ml_mmhg"]))
        ci.v0.append(float(c["v_ml"]) - float(c["c_ml_mmhg"]) * float(c["p_mmhg"]))
        ci.thoracic.append(bool(c.get("thoracic", False)))
        ci.frac.append(float(c["v_ml"]) / float(tab["reference_blood_volume_ml"]))
        ci.p_ref.append(float(c["p_mmhg"]))
        ci.v_ref.append(float(c["v_ml"]))
    ci.ref_bv = float(tab["reference_blood_volume_ml"])
    central = {"heart": 0, "pulm_art": 1, "pulm_ven": 2, "aorta": 3, "svc": 4, "ivc_thor": 5, "ivc_abd": 6}
    for c in comps:
        ci.kind_of.append(central.get(c["id"], 10 if c["kind"] == "bed" else 11))
        ci.region_of.append(-1)
    ci.heart = ci.index["heart"]
    ci.pa = ci.index["pulm_art"]
    ci.pv = ci.index["pulm_ven"]
    ci.aorta = ci.index["aorta"]
    ci.svc = ci.index["svc"]
    ci.ivc_thor = ci.index["ivc_thor"]
    ci.ivc_abd = ci.index["ivc_abd"]
    for r in tab["regions"]:
        rid = r["id"]
        ci.region_index[rid] = len(ci.regions)
        ci.regions.append(rid)
        ci.bed.append(ci.index[rid + "_bed"])
        ci.ven.append(ci.index[rid + "_ven"])
        ci.drain.append(ci.index[r["drains_to"]])
        ci.symp_r.append(float(r["symp_r"]))
        ci.symp_v.append(float(r["symp_v"]))
        ci.hydro.append(float(r["hydro_m"]))
        ci.inlet.append(bool(r.get("thoracic_inlet", False)))
        ci.flow_frac.append(float(r["flow_frac"]))
        ri = len(ci.regions) - 1
        ci.region_of[ci.index[rid + "_bed"]] = ri
        ci.region_of[ci.index[rid + "_ven"]] = ri
        if rid.startswith("arm_") or rid.startswith("leg_"):
            ci.limb_regions[rid] = ri
    return ci


_CACHE: dict[str, Data] = {}


def load_data(data_dir: str | None = None, schema_dir: str | None = None,
              use_cache: bool = True) -> Data:
    if data_dir is None:
        data_dir = default_data_dir()
    if schema_dir is None:
        schema_dir = default_schema_dir()
    key = os.path.abspath(data_dir)
    if use_cache and key in _CACHE:
        return _CACHE[key]
    tables = load_tables(data_dir, schema_dir)
    d = Data()
    d.tables = tables
    if "circulation/compartments" in tables:
        d.circ = build_circ_index(tables["circulation/compartments"])
    if "anatomy/structures" in tables:
        from traumasim.anatomy.loader import index_structures
        index_structures(d)
    d.version = str(tables.get("patients/templates", {}).get("version", "1"))
    if use_cache:
        _CACHE[key] = d
    return d
