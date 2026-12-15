# TraumaSim

A trauma physiology sandbox: injure simulated patients, watch them respond, and try
interventions. **TraumaSim is an entertainment/education sandbox, not a clinical training
device.** Its drug and dose data, intervention outcomes and physiology are simplified
simulation parameters and must never be used as medical guidance.

## Run

Python 3.11+ with no third-party packages (PyYAML is optional for YAML scenarios).

```
python -m traumasim repl [--seed N] [--scenario file]      # text game
python -m traumasim run scenarios/reference/R3_femoral_gsw_tourniquet.json --report out.md --csv out.csv
python -m traumasim batch scenario.json --runs 20 --vary-seed --out batch.csv
python -m traumasim bench                                  # us per patient-step by tier and subsystem
python -m pytest -q                                        # test suite
```

## Layout

- `traumasim/core` world, clock, scheduler, RNG, commands, state (no I/O)
- `traumasim/physio` circulation, blood, fluids, hemorrhage, coagulation, respiration, gas
  exchange, metabolism, rhythm, brain, autonomic
- `traumasim/injury`, `traumasim/anatomy` injury generators on a capsule body model
- `traumasim/interventions`, `traumasim/pharm` treatment devices and drugs
- `traumasim/io` REPL, scenario runner, batch, bench, data loader
- `data/` every physiological constant, with sources in `data/SOURCES.md`
- `scenarios/reference/` validation scenarios with assertions (spec 16.2)

See `PROGRESS.md` for milestone status and `DECISIONS.md` for design choices.
