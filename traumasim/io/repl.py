"""Text REPL: a playable text-only front end (works in Termux)."""
from __future__ import annotations

import json
import sys

from traumasim.api import new_world, cmd
from traumasim.core.units import fmt_clock
from traumasim.core.world import World
from traumasim.io.datastore import load_data

BANNER = ("TraumaSim text REPL - entertainment/education sandbox, NOT a clinical training "
          "device and NOT medical guidance.\nType 'help' for commands.")

_SPARK = " .:-=+*#@"


def _cast(v: str):
    low = v.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        pass
    return v


def _is_number(v: str) -> bool:
    try:
        float(v)
        return True
    except ValueError:
        return False


def _kv(tokens) -> dict:
    d = {}
    for tok in tokens:
        if "=" in tok:
            k, v = tok.split("=", 1)
            d[k] = _cast(v)
    return d


def _cmp(v: float, op: str, ref: float) -> bool:
    if op == "<":
        return v < ref
    if op == ">":
        return v > ref
    if op == "<=":
        return v <= ref
    if op == ">=":
        return v >= ref
    if op in ("==", "="):
        return abs(v - ref) < 1e-6
    if op == "!=":
        return abs(v - ref) >= 1e-6
    return False


def _spark(seq, lo: float, hi: float) -> str:
    out = []
    span = hi - lo if hi > lo else 1.0
    for v in seq[-24:]:
        i = int((v - lo) / span * (len(_SPARK) - 1))
        if i < 0:
            i = 0
        elif i >= len(_SPARK):
            i = len(_SPARK) - 1
        out.append(_SPARK[i])
    return "".join(out)


def _rhythm_name(p) -> str:
    from traumasim.core.enums import RHYTHM_NAMES
    i = int(p.cv.rhythm)
    return RHYTHM_NAMES[i] if i < len(RHYTHM_NAMES) else "?"


def _inject_positional(mech: str, pos: list, params: dict) -> None:
    """Map bare positional tokens to the generator's parameter names."""
    if mech == "gsw" and pos:
        params.setdefault("caliber", pos[0])
    elif mech == "stab" and pos and "at" not in params:
        params["at"] = pos[0]
    elif mech == "blast":
        if len(pos) >= 1:
            params["charge_kg"] = float(pos[0])
        if len(pos) >= 2:
            params["distance_m"] = float(pos[1])
    elif mech == "fall":
        if len(pos) >= 1:
            params["height_m"] = float(pos[0])
        if len(pos) >= 2:
            params["surface"] = pos[1]
        if len(pos) >= 3:
            params["orientation"] = pos[2]
    elif mech == "burn":
        if len(pos) >= 1:
            params["source"] = pos[0]
        if len(pos) >= 2:
            params["tbsa"] = float(pos[1])


class Repl:
    def __init__(self, seed: int = 1, out=None):
        self.out = out or sys.stdout
        self.data = load_data()
        self.world = new_world(seed, data=self.data)
        self.seed = seed
        self.last_seq = 0
        self.running = True

    def p(self, *a) -> None:
        print(*a, file=self.out)

    # --------------------------------------------------------------- core
    def submit(self, c) -> bool:
        r = self.world.submit(c)
        if r.status != 0:
            self.p("error:", r.message)
            return False
        self.world.apply_due()
        self.flush_events()
        return True

    def flush_events(self) -> None:
        evs = self.world.event_log.since(self.last_seq)
        for e in evs:
            self.p("[%s] #%d %s" % (fmt_clock(e.t), e.patient_id, e.text))
            self.last_seq = e.seq

    def handle(self, line: str) -> None:
        parts = line.strip().split()
        if not parts:
            return
        name = parts[0].lower()
        fn = getattr(self, "c_" + name, None)
        if fn is None:
            self.p("unknown command '%s' (try help)" % name)
            return
        fn(parts[1:])

    # ----------------------------------------------------------- commands
    def c_help(self, a) -> None:
        self.p(HELP)

    def c_quit(self, a) -> None:
        self.running = False

    c_exit = c_quit

    def c_spawn(self, a) -> None:
        n = int(a[0]) if a and a[0].isdigit() else 1
        tpl = a[1] if len(a) > 1 else (a[0] if a and not a[0].isdigit() else "adult")
        self.submit(cmd("spawn", params={"n": n, "template": tpl}))

    def c_list(self, a) -> None:
        for pid in self.world.order:
            p = self.world.patients[pid]
            self.p("#%d %s age %d %.0f kg tier T%d status %d" % (
                pid, "M" if p.demographics.sex == 0 else "F", int(p.demographics.age),
                p.demographics.mass_kg, p.tier, p.status))

    def c_focus(self, a) -> None:
        if a:
            self.submit(cmd("focus", int(a[0]), ids=[int(x) for x in a]))

    def c_speed(self, a) -> None:
        if a:
            self.submit(cmd("time", params={"speed": float(a[0].rstrip("x"))}))

    def c_pause(self, a) -> None:
        self.world.clock.paused = True
        self.p("paused at", fmt_clock(self.world.t))

    def c_step(self, a) -> None:
        dt = float(a[0]) if a else 1.0
        self.world.advance(dt)
        self.flush_events()
        self.p("t =", fmt_clock(self.world.t))

    def c_log(self, a) -> None:
        flt = a[0] if a else ""
        for e in self.world.event_log.events[-200:]:
            line = "[%s] #%d %s" % (fmt_clock(e.t), e.patient_id, e.text)
            if flt in line:
                self.p(line)

    def c_save(self, a) -> None:
        fn = a[0] if a else "save.json"
        blob = {"format": "traumasim-save", "seed": self.world.seed,
                "commands": self.world.replay_log(), "snapshot": self.world.snapshot()}
        with open(fn, "w", encoding="utf-8") as f:
            json.dump(blob, f)
        self.p("saved", fn)

    def c_load(self, a) -> None:
        fn = a[0] if a else "save.json"
        with open(fn, "r", encoding="utf-8") as f:
            blob = json.load(f)
        self.world = World.restore(blob["snapshot"], self.data)
        self.last_seq = self.world.event_log.seq
        self.p("loaded", fn, "t =", fmt_clock(self.world.t))

    def c_status(self, a) -> None:
        pid = int(a[0]) if a and a[0].isdigit() else (self.world.focus_ids[0] if self.world.focus_ids else 1)
        detail = "mini"
        for tok in a:
            if tok in ("mini", "full", "inspector"):
                detail = tok
        p = self.world.patients.get(pid)
        if p is None:
            self.p("no patient", pid)
            return
        self.p(json.dumps(self.world.frame(pid, detail), indent=1))

    # ---- injury / environment -----------------------------------------------------------
    def c_injure(self, a) -> None:
        if len(a) < 2:
            self.p("usage: injure <id> <gsw|stab|blast|fall|impact|crush|burn|lesion> ...")
            return
        pid = int(a[0])
        mech = a[1].lower()
        params = {"mechanism": mech}
        pos = []
        rest = a[2:]
        i = 0
        while i < len(rest):
            tok = rest[i]
            if tok == "at" and i + 1 < len(rest):
                params["at"] = rest[i + 1]; i += 2; continue
            if tok == "dir" and i + 1 < len(rest):
                params["dir"] = [float(x) for x in rest[i + 1].split(",")]; i += 2; continue
            if "=" in tok:
                k, v = tok.split("=", 1); params[k] = _cast(v); i += 1; continue
            pos.append(tok); i += 1
        _inject_positional(mech, pos, params)
        self.submit(cmd("injure", pid, params=params))

    def c_env(self, a) -> None:
        self.submit(cmd("set_env", params=_kv(a)))
        self.p("environment updated")

    # ---- treatment / drugs / assessment -------------------------------------------------
    def c_treat(self, a) -> None:
        if len(a) < 2:
            self.p("usage: treat <id> <action> [target=.. key=val .. force]")
            return
        pid = int(a[0])
        params = {"action": a[1]}
        for tok in a[2:]:
            if tok == "force":
                params["force_success"] = True
            elif "=" in tok:
                k, v = tok.split("=", 1); params[k] = _cast(v)
        self.submit(cmd("treat", pid, params=params))

    def c_give(self, a) -> None:
        if len(a) < 2:
            self.p("usage: give <id> <drug> [dose] [route]")
            return
        pid = int(a[0])
        params = {"drug": a[1]}
        for tok in a[2:]:
            if "=" in tok:
                k, v = tok.split("=", 1); params[k] = _cast(v)
            elif _is_number(tok):
                params["dose_mg"] = float(tok)
            else:
                params["route"] = tok
        self.submit(cmd("give_drug", pid, params=params))

    def c_assess(self, a) -> None:
        if not a:
            self.p("usage: assess <id> [vitals|pulses|cap_refill|gcs|penlight|breath_sounds|palpation|oculocephalic|log_roll]")
            return
        pid = int(a[0])
        kind = a[1] if len(a) > 1 else "vitals"
        self.submit(cmd("assess", pid, params={"kind": kind}))

    def c_move(self, a) -> None:
        if not a:
            self.p("usage: move <id> [drag|carry|roll|log_roll|sit_up]")
            return
        pid = int(a[0])
        mv = a[1] if len(a) > 1 else "roll"
        self.submit(cmd("move_patient", pid, params={"move": mv}))

    # ---- explain / run until / watch ----------------------------------------------------
    def c_explain(self, a) -> None:
        if len(a) < 2:
            self.p("usage: explain <id> <variable>")
            return
        pid = int(a[0])
        var = a[1]
        p = self.world.patients.get(pid)
        if p is None:
            self.p("no patient", pid); return
        from traumasim.core.explain import chain
        ch = chain(p.explain, var, 4)
        if not ch or (len(ch) == 1 and ch[0] == var):
            self.p("no explanation recorded for '%s' (focus the patient and advance time)" % var)
        else:
            self.p(" | ".join(ch))

    def c_run(self, a) -> None:
        # run until <var> <op> <value> | run until arrested|dead
        from traumasim.io.scenario import resolve
        if not a or a[0] != "until":
            self.p("usage: run until <var> <</>/<=/>=/==> <value>  |  run until arrested")
            return
        rest = a[1:]
        pid = self.world.focus_ids[0] if self.world.focus_ids else (self.world.order[0] if self.world.order else 1)
        if len(rest) == 1 and rest[0] in ("arrested", "dead", "alive"):
            var, op, val = rest[0], "==", 1.0
        elif len(rest) >= 3:
            var, op = rest[0], rest[1]
            val = float(rest[2])
        else:
            self.p("usage: run until <var> <op> <value>")
            return
        p = self.world.patients.get(pid)
        if p is None:
            self.p("no patient", pid); return
        t_cap = self.world.t + 6.0 * 3600.0
        met = False
        while self.world.t < t_cap:
            self.world.advance(1.0)
            self.flush_events()
            v = resolve(self.world, p, var)
            if _cmp(v, op, val):
                met = True
                break
        self.p("%s at %s: %s = %.3g" % ("reached" if met else "timeout", fmt_clock(self.world.t), var, resolve(self.world, p, var)))

    def c_watch(self, a) -> None:
        pid = self.world.focus_ids[0] if self.world.focus_ids else (self.world.order[0] if self.world.order else 1)
        secs = 10.0
        if a and a[0].isdigit():
            pid = int(a[0])
            if len(a) > 1 and _is_number(a[1]):
                secs = float(a[1])
        elif a and _is_number(a[0]):
            secs = float(a[0])
        p = self.world.patients.get(pid)
        if p is None:
            self.p("no patient", pid); return
        hist_hr, hist_map, hist_spo2 = [], [], []
        steps = int(secs / 0.5)
        for _ in range(max(1, steps)):
            self.world.advance(0.5)
            hist_hr.append(p.cv.hr); hist_map.append(p.cv.map); hist_spo2.append(p.resp.spo2 * 100.0)
            self.p("[%s] #%d HR %3.0f %s  MAP %3.0f %s  SpO2 %3.0f%% %s  RR %2.0f  %s" % (
                fmt_clock(self.world.t), pid, p.cv.hr, _spark(hist_hr, 40, 180),
                p.cv.map, _spark(hist_map, 20, 120), p.resp.spo2 * 100.0, _spark(hist_spo2, 70, 100),
                p.resp.rr, _rhythm_name(p)))
        self.flush_events()


HELP = """commands:
  spawn [n] [template]        list                      focus <id> [id..]
  injure <id> <mech> ...      treat <id> <action> ...   give <id> <drug> <dose> [route]
  assess <id> <kind>          env key=val ...           move <id> <drag|roll|..>
  status <id> [full|inspector]  watch <id> [secs]       explain <id> <var>
  speed <x>   pause   step <seconds>   run until <var> <op> <value>
  log [filter]   save <file>   load <file>   help   quit

injure mechanisms: gsw <caliber> at <region> dir x,y,z | stab at <region> |
  blast <kg> <m> | fall <m> <surface> <orient> | burn <source> <tbsa> | lesion type=.. ..
assess kinds: vitals pulses cap_refill gcs penlight breath_sounds palpation
  oculocephalic log_roll
"""


def run_repl(seed: int = 1, scenario: str | None = None) -> int:
    r = Repl(seed)
    r.p(BANNER)
    if scenario:
        from traumasim.io.scenario import build_world, load_scenario, validate_scenario
        sc = load_scenario(scenario)
        errs = validate_scenario(sc)
        if errs:
            r.p("scenario errors:", "; ".join(errs))
            return 1
        r.world = build_world(sc, seed, interactive=True, data=r.data)
        r.world.advance(0.01)
        r.flush_events()
        r.p("scenario: %s" % sc.get("name", ""))
        if sc.get("description"):
            r.p(sc["description"])
    while r.running:
        try:
            line = input("ts> ")
        except EOFError:
            break
        except KeyboardInterrupt:
            r.p("")
            continue
        r.handle(line)
    return 0
