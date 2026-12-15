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

## M2: circulation, blood, fluids, hemorrhage, coagulation, respiration, metabolism, rhythm
- T2 circulation: implicit-Euler RC network (regional series chains eliminated to affine flows,
  4x4 central solve), algebraic heart (bracketed Illinois root for Q, arrest branch, heart volume
  absorbs the conservation residual), venous-collapse waterfalls at the thoracic inlet and the
  abdominal IVC (IAP-dependent), brain ICP waterfall, regional autoregulation.
- Hemorrhage as implicit conductances (vessel calibre, wound geometry, spasm, clot, tourniquet cuff
  pressure vs arterial/venous pressure), internal cavity pressure and tamponade.
- Blood: haemoglobin/plasma/RBC volumes, transfusion products (PRBC, plasma, platelets, whole blood),
  citrate chelation of iCa, potassium load with cellular uptake and renal excretion; fluids
  (crystalloid distribution, capillary refill from interstitium, urine output, ledger).
- Coagulation (factor and platelet consumption, dilution, acidosis/hypothermia/hypocalcaemia
  penalties, clot strength), respiration (chemoreflex with hypocapnic dog-leg, non-chemical drive),
  gas exchange (shunt/dead space, SpO2/PaO2/PaCO2/EtCO2), metabolism (regional O2 deficit, lactate
  with catecholamine glycolysis and cuff-trapped lactate, base deficit, pH), rhythm (sinus/brady/
  tachy, hyperkalaemic and hypoxic VF/PEA/asystole, ROSC estimate), autonomic baroreflex with a
  linearly implicit relaxation (stable to dt = 5 s), interim neuro (perfusion-driven consciousness
  level, GCS from level and brainstem function).
- Minimal interventions for the gate scenarios (IV access, infusions, controlled bleeds, tourniquet,
  calcium); full kit and PK/PD come with M5.
- Scenario runner (`python -m traumasim run`), schema validation, Markdown report and CSV export,
  batch runs with summary statistics, `bench`, REPL `--scenario`.
- Reference scenarios passing: R1 (rest: HR 64.0-64.3, MAP drift 0.13%, lactate 1.00),
  R2 (ATLS classes I-IV: HR 71/90/133/179, SBP 119/111/97/66, shock index rising, lactate 1.30/1.65/2.25),
  R3 (femoral GSW: untreated LOC 490 s, arrest 620 s; tourniquet at 60 s stops bleeding, survives 6 h,
  limb ischaemia 358 min), R4 (venous tourniquet bleeds faster: 438 vs 305 mL/min at 180 s),
  R14 (massive transfusion: iCa 1.20 -> 0.78, contractility 0.82; calcium restores iCa 1.23).
  T1-focused variants of R2/R3 give near-identical numbers.
- Conservation residual: ~4e-11 mL (T2), ~2e-10 mL (T1). Stable and bounded for dt in {0.1, 0.5, 1, 2, 5} s.
- Tests: 55 passed (49 s, CPython 3.13; also green on 3.12).
- Perf (`python -m traumasim bench`, 50 patients): T2 128 us per patient-step on CPython 3.12
  (134 on 3.13; budget 150), 78x real time; T1 fast-group step 93 us. Largest share: circulation ~50 us.
