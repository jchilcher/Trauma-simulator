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
        self.world.advance(0.0)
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
        pid = int(a[0]) if a else (self.world.focus_ids[0] if self.world.focus_ids else 1)
        p = self.world.patients.get(pid)
        if p is None:
            self.p("no patient", pid)
            return
        self.p(json.dumps(self.world.frame(pid, "mini"), indent=1))


HELP = """commands:
  spawn [n] [template]     list                 focus <id> [id..]
  speed <x>                pause                step <seconds>
  status <id>              log [filter]         save <file>   load <file>
  help                     quit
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
