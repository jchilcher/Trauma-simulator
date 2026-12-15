# Progress

## M0: scaffold
- RNG (xoshiro128**/splitmix32 with C reference vectors), clock, multi-rate scheduler skeleton,
  commands, event log, serialization (snapshot/restore/state hash), data loader with JSON-schema
  validation, REPL skeleton, pytest harness.
- Tests: 10 passed.

## M1: anatomy and injury
- 565 structures (206 bones, 69 joints/ligaments, 113 vessels, 60 nerves, 30 cord segments, 23 organs,
  11 brain regions, 2 eyes, 30 muscle compartments, 21 skin regions) as capsules; authored by
  `tools/author_anatomy.py`, mirrored at load; uniform-grid spatial index; `tools/anatomy_view.py`.
- Injury generators: gunshot/shotgun/fragment tracks (drag, yaw, expansion, fragmentation, permanent
  and temporary cavity, bone deflection and secondary fragments), stab, blast (Kinney-Graham
  overpressure/impulse, primary/secondary/tertiary/quaternary), falls and impacts (force paths,
  lognormal tolerance, head kinematics/HIC, ribs/flail, commotio), crush, burns (Henriques-Moritz),
  environmental exposure, explicit lesions.
- R16 (200 seeds, 5 m feet-first, concrete): calcaneus 0.52, tibia 0.33, TL spine 0.27, pelvis 0.25,
  femur 0.15, cervical 0.05. R15: severity decreases monotonically with distance; blast lung at 2 m only.
- Tests: 33 passed. Track march: 2-8 ms per projectile (CPython 3.12).
