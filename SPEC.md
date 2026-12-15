# TraumaSim: Specification v1.0

Working title; rename freely. Python package name: `traumasim`.

## 0. Instructions to the implementing agent

You are building Iteration 1 of TraumaSim from this spec, autonomously, in one session.

- Read the entire spec before writing code.
- Build milestones M0 to M9 in order (section 19). A milestone is done only when its gate passes. Do not start the next milestone with failing tests.
- Do not ask questions. When the spec is silent or ambiguous, choose the option that best preserves, in priority order: (1) determinism, (2) portability (section 4), (3) phone performance, (4) physiological plausibility. Record each such choice in `DECISIONS.md` (one line: decision, reason, section).
- No stubs, no placeholder logic, no `TODO` in shipped code paths. Placeholder art is allowed (section 17.4); placeholder physiology is not.
- Physiological constants live in `data/`, not code. Cite a source for each non-obvious constant in `data/SOURCES.md` (author, year, title). Where literature disagrees, pick a mid value and note the range.
- Keep `traumasim/core`, `traumasim/physio`, and `traumasim/signs` free of I/O, wall-clock time, threads, and global mutable state.
- After each milestone: run the full test suite, update `PROGRESS.md` (what works, test counts, perf numbers), commit with message `M<n>: <summary>`.
- This is an entertainment and education sandbox, not a clinical training device. State that in the README and the app's About screen. Drug and dose data must never be presented as medical guidance.

## 1. Product summary

A sandbox where the user spawns adult casualties, inflicts injuries (penetrating, blast, blunt and falls, environmental), applies treatments, and watches the body respond. Physiology is computed by a text-only Python simulation core that manages classes, objects, and their properties. All visuals, sounds, and captions are derived from simulation state; the renderer never computes physiology.

| Iteration | Target | Scope |
|---|---|---|
| 1 (this build) | Android phone, Chrome | Python core + text REPL + static web app (Three.js) with the core running in-browser via Pyodide. Also runs in desktop browsers and headless under CPython (PC or Termux). |
| 2 (future) | PC | Same web app with desktop layouts, optional native CPython backend over WebSocket for more full-detail patients, real anatomy assets. |
| 3 (future) | Arma Reforger mod | Enforce Script port of the reduced-detail tier (T2), driven by the same data tables, validated against the same scenarios. |

Iteration 1 must not build iteration 2 or 3 features, and must not block them (sections 4 and 20).

## 2. Decisions already made (do not revisit)

| Topic | Decision |
|---|---|
| Physiology core | Custom model. Pulse Physiology Engine is used only offline and optionally, to compare curves. |
| Gameplay | Sandbox: inflict, treat, observe. No scoring or missions in iteration 1. |
| Time | Fixed-step multi-rate simulation. Real-time with speed control (pause, 0.25x to 60x) plus headless max speed. |
| Anatomy granularity | Hybrid: all 206 bones, major ligaments, vessels and nerves to named major branches. |
| Circulation | Lumped compartment model; vitals emerge from the equations. |
| Neuro | Regional brain + ICP/CPP. Herniation drives posturing, pupils, respiratory pattern, GCS. |
| Mechanisms | Penetrating, blast, blunt and falls, environmental (cold, heat, burns). |
| Treatments | Full kit (section 13). |
| Time span | Plausible for 6 h post-injury. |
| Variation | Seeded RNG, varied patients. |
| Injury input | Tap 3D body + pick mechanism; scenario files (JSON; YAML if PyYAML is importable). |
| Visuals | Three.js static web app. Realistic skin with x-ray/cutaway toggle. Procedural animation from state. Realistic gore. |
| Panels | Patient monitor, internal state inspector, causal event log, trend charts. |
| Audio | Captions for speech; procedural sounds (breathing, stridor, gurgling, moaning, monitor tones). |
| Hosting | Static files only. Python runs in a Web Worker via Pyodide. No server required. |
| Scale | 50+ concurrent patients via level-of-detail tiers (section 6). |
| Python | 3.12+ (must also run on the Python version shipped by the pinned Pyodide). numpy allowed outside the core (tools, batch, analysis). Core is pure Python. |
| Assets | Procedural placeholder meshes; real models swap in via asset slots. |
| Validation | Unit tests, reference scenarios with literature ranges, optional Pulse comparison. |

## 3. Architecture

Layers; dependencies point downward only.

```
L5  web viewer (JS, Three.js)        consumes PresentationFrame, sends Commands
L4  bridge (Web Worker + Pyodide)    protocol adapter, no logic
L3  interfaces                        REPL, scenario runner, batch, bench
L2  signs layer                       PhysioState -> PresentationFrame (pure)
L1  simulation core                   World, Patient, subsystems, injury, interventions, pharm
L0  data tables (JSON)                anatomy, circulation, injury, interventions, drugs, templates, thresholds
```

Rules:
- L1 is the single source of truth. L2 is a pure function of L1 state, sim time, and a separate presentation RNG stream, so visual randomness never alters physiology.
- Visual-only state (camera, selection, animation phase) lives in L5.
- Every interaction from any interface is a `Command` (section 15.1), logged with its sim time. State = f(seed, initial config, command log). Replays are command logs.

## 4. Portability rules (for iteration 3)

The core (L1) and signs layer (L2) must be portable to Enforce Script by mechanical translation.
- Classes with explicitly declared, typed fields (`@dataclass(slots=True)`). No dynamic attributes, metaclasses, descriptors, monkeypatching, or `__getattr__`.
- No exceptions for control flow. Validate inputs at L3; return status codes inside L1. (Enforce Script lacks exceptions; verify at iteration 3.)
- No generators, closures, lambdas, or recursion in L1/L2 hot paths. Plain loops over lists.
- Enums as `IntEnum`. Dicts keyed by int or str only.
- Allowed imports in L1/L2: `math`, `dataclasses`, `enum`, `typing`, `json` (loaders only), `hashlib` (state hash only). No numpy, no `random`.
- All tunables in JSON data. Code contains equations, not magic numbers (true mathematical constants and unit conversions excepted).
- RNG: in-house xoshiro128** on 32-bit words (masked Python ints), seeded via splitmix32. Independent streams per patient and per purpose (injury, physiology noise, presentation).
- Precision: Python floats are 64-bit; Enforce Script floats are likely 32-bit. Avoid formulations that need float64 to stay stable (for example, subtracting large near-equal pressures; integrate deltas instead). Cross-runtime parity is tolerance-based.
- T2 (section 6) is the Reforger reference model; keep it lean and self-contained.

## 5. Units and conventions

| Quantity | Unit |
|---|---|
| time | s (sim time, float) |
| volume | mL |
| pressure | mmHg |
| flow | mL/s internally; L/min for display |
| resistance | mmHg·s/mL |
| compliance | mL/mmHg |
| temperature | °C internally; °C/°F display toggle |
| mass | kg |
| length | m for geometry; mm for pupils and wound sizes |
| energy | J |
| concentrations | per data table: Hb g/dL, lactate mmol/L, K+ mEq/L, iCa mmol/L, glucose mg/dL |
| fractions | 0..1 |

Body frame: right-handed, meters, Y up, origin at the midpoint between the heels on the ground, +Z anterior, +X toward the patient's left. Rest pose: anatomical position, standing, authored at 1.75 m and scaled per patient. Supine, prone, recovery, and sitting are transforms applied by the renderer and by injury geometry.

Left/right are anatomical (patient's). Author one side and mirror programmatically via a `side` field.

## 6. Clock, scheduling, level of detail

### 6.1 Clock
- `World.t` in seconds. Master step 10 ms. Subsystems run at their own rates on integer multiples of the master step.
- Real-time mode: per frame, advance sim time by `speed × wall_dt` within a per-frame budget. If over budget, effective speed drops and the UI shows it.
- Headless: advance as fast as possible.

### 6.2 Tiers

| Tier | Use | Circulation | Respiration | Rates |
|---|---|---|---|---|
| T0 Focus | patient being viewed; default 1, max 4 (configurable) | pulsatile: time-varying elastance ventricles, valves, beat-resolved | breath-resolved pleural pressure, lung volume, capnogram | CV 200 Hz, resp 50 Hz, other subsystems 1 Hz |
| T1 Near | on screen or recently touched | T2 equations at a higher rate | breath-averaged | CV/resp 10 Hz, others 1 Hz |
| T2 Background | everyone else; Reforger reference | quasi-steady (section 8.3), stable for dt up to 5 s | breath-averaged | 2 Hz (auto-lowered at high speed); thermal 0.2 Hz |

- Canonical state (compartment volumes, blood composition, gas tensions, neuro, thermal, and so on) is shared by all tiers. T0 adds a pulsatile sub-state (cardiac phase, chamber volumes, valve states, instantaneous pressures) that is initialized from canonical state on promotion and folded back as cycle averages on demotion. Blood volume is conserved exactly across transitions.
- Promotion/demotion happens at the start of a master step. Hysteresis: a patient demoted from T0 cannot be re-promoted within 2 s.
- Waveforms for T1/T2 patients are synthesized in L2 from mean state (section 14.3), so any patient can be shown on the monitor.
- Speed management: above 4x, T0 patients run T1 math (waveforms synthesized); above 10x, T1 runs at 2 Hz; T2 dt rises up to 5 s. The UI shows effective speed.
- Stagger T2 updates across master steps (patient i updates when step mod k == i mod k) to avoid frame spikes.

### 6.3 Update order (per patient, per scheduled step)
1. Apply queued commands (injuries, interventions, drugs, assessments, handling).
2. Injury progression: bleed sites, hematoma growth, pleural air leaks, edema, compartment pressures.
3. Fluids and blood composition: losses, infusions, transcapillary shifts.
4. Circulation (tier-dependent).
5. Respiration and gas exchange.
6. Metabolism and acid-base.
7. Intracranial dynamics, brain regions, spinal cord, peripheral nerves.
8. Autonomic integration: baroreflex, chemoreflex, pain, stress, Cushing response.
9. Thermal.
10. Coagulation and clot state.
11. Pharmacokinetics and pharmacodynamics.
12. Pain.
13. Tissue ischemia accounting and damage progression.
14. Event detection (threshold crossings) and explainer bookkeeping.

Subsystems update state in place in this order; the order is part of the spec. Autonomic outputs computed at step k affect circulation at step k+1.

## 7. Object model

All classes are `@dataclass(slots=True)`. Field lists are minimums.

### 7.1 World
`t, seed, rng_root, environment: Environment, patients: dict[int, Patient], focus_ids: list[int], command_log: list[Command], event_log: EventLog, speed, history: HistoryStore, snapshots: SnapshotStore, config: Config`

### 7.2 Environment
`ambient_c, humidity, wind_mps, precipitation (0..1), immersion (none|partial|full), water_c, ground_type (dirt|grass|concrete|snow|water), ground_c, altitude_m, light_lux, enclosed (bool, for blast)`

### 7.3 Patient
`id, demographics, traits, tier, pose (supine|prone|recovery|sitting|standing), body: BodyGraph, cv: Cardio, blood: Blood, fluids: FluidCompartments, resp: Resp, neuro: Neuro, autonomic: Autonomic, thermal: Thermal, metabolic: Metabolic, coag: Coag, pharm: Pharm, pain: Pain, wounds: list[Wound], bleeds: list[BleedSite], devices: list[Device], clothing: list[Covering], status: LifeStatus, rng: PatientRNG, explain: ExplainBuffer`

`LifeStatus`: alive, arrest (clinical death, reversible), dead (irreversible: whole-brain infarction or arrest beyond data-defined limits). Simulation continues during arrest so CPR and defibrillation can work.

### 7.4 Demographics, traits, baselines (generated from seed)
- Demographics: `age (default 18-55), sex, height_m, mass_kg, body_fat_frac, fitness (0..1)`.
- Traits, sampled from bounded normal distributions in `data/patients/templates.json`: baroreflex gain, catecholamine sensitivity, pain tolerance, seizure threshold, shivering gain, coagulation reserve, hemorrhage tolerance, cerebral autoregulation lower limit, airway difficulty, vasovagal susceptibility, hemispheric language dominance (default left).
- Derived baselines: blood volume (male ~70 mL/kg, female ~65 mL/kg, adjusted for body fat), resting HR (fitness), Hb, platelets, fibrinogen, BMR, lung volumes (reference equations by height, sex, age), stressed and unstressed vascular volumes.

### 7.5 Body graph
- `BodyGraph`: `structures: dict[str, Structure]`, adjacency lists (vessel tree, nerve tree, bone-joint-bone chains), region index, spatial index (uniform grid or BVH over capsules).
- `Structure` base: `id, name, kind, side, region, shapes: list[Capsule], integrity (0..1), function (0..1, derived), damage: list[DamageRecord], ischemia_dose, tissue_class, pain_weight, perfusion_source (circulation compartment id)`.

| Kind | Extra fields |
|---|---|
| Bone | `fracture (none|incomplete|simple|comminuted)`, `open`, `displacement_mm`, `angulation_deg`, `stable`, `bleed_capacity_ml` (data; e.g., femur ~1000-1500, pelvis up to several liters, tibia ~500, humerus ~500-750), `splinted` |
| Joint/Ligament | `grade (0..3)`, `dislocated`, `stability (0..1)`, joint range limits |
| Vessel | `vtype (artery|vein)`, `diameter_mm`, `compartment_id`, `lumen_damage (0..1)`, `transected`, `occlusion (0..1)` from tourniquet, clot, compression, spasm, `compressible (yes|junctional|no)` |
| Nerve | `nerve_type (cranial|spinal_root|plexus|peripheral|sympathetic_chain)`, `conduction (0..1)`, `motor_targets`, `sensory_region`, `autonomic` flags |
| SpinalSegment | `level (C1..S5)`, `cord_integrity (0..1)`, `injury (none|incomplete|complete)`, `edema` |
| Organ | `organ_type`, `injury_grade (0..5, AAST-like)`, `bleeds_into (peritoneal|pleural|retroperitoneal|pericardial|external)` |
| MuscleCompartment | `pressure_mmhg`, `excess_volume_ml`, `necrosis (0..1)`, `myoglobin_release` |
| SkinRegion | `perfusion`, `temp_c`, `sweat`, `wetness`, `burn_depth`, `contusions`, `tbsa_frac` |
| BrainRegion | section 10.2 |
| Eye | section 10.6 |

### 7.6 Anatomy content (minimum)
- Bones: all 206, named per Terminologia Anatomica (English). Small bones (carpals, tarsals, phalanges, sesamoids, ossicles) are listed individually but may share group shapes and behavior.
- Joints and ligaments: spine (ALL, PLL, ligamentum flavum, interspinous, per region), atlanto-occipital and atlantoaxial, shoulder (glenohumeral capsule, coracoclavicular, AC), elbow (UCL, RCL, annular), wrist (scapholunate, TFCC), hip (iliofemoral, ischiofemoral, pubofemoral, ligamentum teres), knee (ACL, PCL, MCL, LCL, menisci), ankle (ATFL, CFL, PTFL, deltoid, syndesmosis), pelvis (anterior and posterior sacroiliac, sacrospinous, sacrotuberous, pubic symphysis).
- Arteries: ascending aorta, arch, descending thoracic, abdominal aorta (supra- and infrarenal), brachiocephalic, common/internal/external carotid, vertebral, basilar, circle of Willis segments (ACA, MCA, PCA, communicating), middle meningeal, subclavian, axillary, brachial, deep brachial, radial, ulnar, palmar arches (grouped), coronary (LAD, LCx, RCA), intercostals (grouped per side), internal thoracic, celiac, splenic, hepatic, SMA, IMA, renal, common/internal/external iliac, gluteal, common femoral, profunda femoris, superficial femoral, popliteal, anterior tibial, posterior tibial, peroneal, dorsalis pedis, pulmonary trunk, left and right pulmonary arteries.
- Veins: SVC, IVC (infrarenal, suprarenal, hepatic segment), brachiocephalic, internal and external jugular, subclavian, axillary, cephalic, basilic, femoral, great saphenous, popliteal, iliac, renal, hepatic, portal, pulmonary veins (grouped per side), dural sinuses (grouped), vertebral venous plexus (grouped).
- Nerves: cranial nerves I-XII (II, III, IV, VI, VII, IX, X, XII behaviorally relevant), spinal cord segments C1-S5, roots grouped per level, phrenic (C3-5), brachial plexus (trunks grouped), median, ulnar, radial, musculocutaneous, axillary, long thoracic, femoral, obturator, sciatic, tibial, common peroneal, sural (grouped), cervical sympathetic chain, vagus.
- Organs: brain regions (10.2), eyes, airway (larynx, trachea, main bronchi), lungs (5 lobes), heart (chambers as sub-fields), pericardium, liver, spleen, kidneys, pancreas, stomach, small bowel, colon, bladder, diaphragm, thyroid.
- Muscle compartments: forearm (volar, dorsal, mobile wad), hand (grouped), upper arm (anterior, posterior), gluteal, thigh (anterior, posterior, medial), leg (anterior, lateral, superficial posterior, deep posterior), foot (grouped).
- Skin regions: at least 20 (scalp, face, neck, chest, abdomen, upper back, lower back, buttocks, perineum, and per side: upper arm, forearm, hand, thigh, leg, foot), each with an adult Lund-Browder TBSA fraction.

### 7.7 Geometry
- Each structure has 1..n capsules (segment endpoints + radius) in the rest-pose body frame. Vessels and nerves are capsule chains following plausible courses. Organs are capsule clusters or ellipsoid approximations. Target accuracy ±2 cm for major structures at 1.75 m.
- One geometry source serves three uses: wound-track intersection, x-ray rendering (17.4), and tap-to-structure lookup.
- `tools/anatomy_view.py` (dev-only, matplotlib) renders front and side orthographic projections of all capsules to PNG for sanity checks before the web viewer exists.

## 8. Circulation, blood, fluids

### 8.1 Compartment network
Each compartment: volume, unstressed volume, compliance (optional nonlinear P-V). Connections: resistance; valves as diodes.
- Heart: RA, RV, LA, LV, pericardial space.
- Pulmonary: pulmonary arteries; pulmonary capillaries/veins (split per side if it simplifies V/Q coupling).
- Systemic arterial: aorta and large arteries.
- Regional beds (arterial+capillary) and regional veins: brain, coronary, upper limb L, upper limb R, splanchnic (liver, gut, spleen), kidneys, trunk muscle and skin, lower limb L, lower limb R.
- Central veins: SVC, thoracic IVC, abdominal IVC.
- Sinks and third spaces: external, pleural L/R, peritoneal, retroperitoneal, pelvic, per-limb tissue (fracture hematoma, compartment), intracranial spaces.

Every named Vessel maps to a compartment. A bleeding vessel draws from its compartment.

### 8.2 T0 pulsatile model
- Ventricles: time-varying elastance `P = E(t)·(V − V0)`, `E(t) = Emin + (Emax − Emin)·e(t)` with a normalized activation curve. Emax scales with contractility (sympathetic tone, myocardial ischemia, acidosis, iCa, hypothermia, drugs).
- Atria: low-amplitude elastance; atrial kick lost in AF.
- Valves: ideal diodes with small forward resistance.
- Rhythm drives activation timing (8.6). Integrator: RK4 or semi-implicit; must be stable at 200 Hz across all parameter ranges in data (tested).
- Intrathoracic pressure from respiration (9.3) applies to thoracic compartments: enables pulsus paradoxus, respiratory variation, and BVM/positive-pressure effects on venous return.
- Pericardial pressure from pericardial volume via an exponential P-V curve (tamponade).
- References: Smith et al. 2004 minimal CVS model; Ursino 1998 baroreflex model; Pulse engine documentation for parameter ranges.

### 8.3 T2 quasi-steady model (also used by T1)
- Per step: mean systemic filling pressure from stressed volumes and compliances. Cardiac output from the intersection of a Guyton venous return curve and a cardiac function (Starling) curve, where SV depends on preload, contractility, afterload, HR, rhythm, and filling restriction (pericardial pressure, intrathoracic pressure, tension pneumothorax). Partition flow across regional beds by regional conductance (autonomic tone, autoregulation, compression, tourniquets). Update compartment volumes from net flows and losses over dt.
- Unconditionally stable for dt up to 5 s (tested by dt sweep).
- Outputs: HR, SV, CO, MAP, SBP and DBP estimates (from SV, arterial compliance, HR), CVP, regional flows, coronary and cerebral perfusion pressures.

### 8.4 Blood composition
`volume, rbc_volume (Hct, Hb), plasma_volume, platelets, fibrinogen, factor_activity (0..1), ionized_ca, k, lactate, hco3, glucose, temp, citrate_load, dilution_fraction`
- Losses remove whole blood proportionally. Infusions add their composition: crystalloid (no cells or factors), PRBC (high Hct, citrate, K+ load), plasma (factors), whole blood (all), platelets.
- Fluid temperature mixes into core temperature by heat balance (cold products cool the patient).

### 8.5 Fluid compartments
- Intravascular, interstitial, intracellular. Starling-type exchange: after hemorrhage, interstitial refill restores plasma volume over hours and dilutes Hct; crystalloid redistributes so roughly 20-30% stays intravascular after 1 h; burns and severe shock raise capillary leak.
- Urine output from renal perfusion pressure and a volume-status hormone proxy; mannitol causes osmotic diuresis.

### 8.6 Rhythm
- States: sinus (rate from autonomic; labeled brady/tachy by rate), atrial fibrillation, ventricular tachycardia (pulsed and pulseless), ventricular fibrillation, PEA, asystole.
- Transition hazards (per-second probabilities, data) driven by: myocardial ischemia (coronary perfusion pressure, DO2), hyperkalemia, hypothermia (AF below ~32 °C; VF risk rising below ~28 °C; rough handling raises VF risk in severe hypothermia), severe hypoxia and acidosis, direct cardiac injury, commotio cordis (precordial impact), progression of tension pneumothorax, tamponade, or hypovolemia to PEA, drugs.
- Arrest: no effective output except via CPR. Defibrillation converts shockable rhythms with probability depending on arrest duration and metabolic state. ROSC is possible.

### 8.7 Hemorrhage
- `BleedSite`: `source_structure, compartment_from, destination (external|pleural_L|pleural_R|peritoneal|retroperitoneal|pericardial|tissue:<region>|intracranial:<space>), hole_conductance, character (arterial|venous|capillary|mixed), compressibility, applied_pressure, packing, hemostatic_agent, clot_strength (0..1), rate_ml_s (derived)`.
- Rate = conductance × (source pressure − destination back-pressure) × (1 − occlusion) × (1 − clot_strength). Back-pressure rises in closed spaces (tissue compartments, pericardium, intracranial, pelvis with binder), which can tamponade bleeding.
- Partial arterial lacerations bleed more and longer than complete transections (retraction and spasm), via a vasospasm factor by injury type.
- Clot dislodgement risk rises with SBP (fluid boluses pushing SBP above ~90-100 mmHg), movement, and handling.
- Fracture bleeding is capped by bone `bleed_capacity_ml`, reduced by stabilization (splint, traction splint, pelvic binder).

### 8.8 Coagulation
- Global competence from platelets, fibrinogen, factor activity, temperature (enzyme slowing below ~35 °C), pH (below ~7.2), iCa, dilution, and acute traumatic coagulopathy (tissue injury × shock severity, onset within minutes, includes a hyperfibrinolysis component).
- TXA reduces the fibrinolysis component; full effect within 3 h of injury, reduced or adverse later (data-driven).
- Per-site clot growth rate = global competence × local factors (flow velocity, hemostatic agent, applied pressure, packing).
- Display-only derived labs: PT/INR-like value, platelet count, fibrinogen.

## 9. Respiration, gas exchange, metabolism

### 9.1 Airway
- `patency (0..1)`. Obstruction sources: tongue (supine, low GCS, probabilistic; relieved by jaw thrust, NPA, OPA, recovery position), blood, vomit (aspiration if protective reflexes are lost: GCS ≤ 8 or sedated), facial or neck trauma, expanding neck hematoma, inhalation-burn edema (progresses over hours), foreign body.
- `protected` flag (cuffed ETT or cricothyroidotomy). `reflexes` (gag, cough) from brainstem function and drugs.
- Sound classes: snoring (partial soft-tissue obstruction), gurgling (fluid), stridor (upper airway narrowing), silence with effort (complete obstruction; see-saw chest and abdomen).

### 9.2 Lungs and pleura (per side)
- Lung: `alveolar_volume, compliance, shunt_fraction, dead_space, contusion (0..1), atelectasis, aspiration (0..1)`.
- Pleura: `air_ml, blood_ml, one_way_leak`, open wound with hole area.
- Open pneumothorax: when the wound area approaches tracheal cross-section, air preferentially enters via the wound.
- Tension pneumothorax: air accumulates per breath via the one-way leak; pleural pressure rises; ipsilateral collapse, mediastinal shift (tracheal deviation is a late sign), impaired venous return (obstructive shock), contralateral compression.
- Hemothorax: pleural blood volume; massive above ~1500 mL.
- Flail segment: ≥3 adjacent ribs each fractured in ≥2 places; paradoxical motion, added work of breathing, underlying contusion.
- Blast lung: primary blast adds bilateral contusion and shunt.

### 9.3 Ventilation and drive
- Drive = medulla/pons function × chemoreceptor input (PaCO2, PaO2 below ~60 mmHg, pH) × modifiers (pain, fear, sympathetic tone, opioids, benzodiazepines, ketamine (relatively preserves drive), hypothermia).
- Mechanical capacity: diaphragm (phrenic C3-5), intercostals (T1-T11), chest wall integrity, rib-fracture splinting (pain), airway patency, pleural state, fatigue (prolonged high work of breathing leads to falling ventilation).
- Outputs: RR, tidal volume, minute and alveolar ventilation, pattern enum.
- Patterns: normal, tachypneic, shallow/splinted, Kussmaul (metabolic acidosis), Cheyne-Stokes (bilateral hemispheric or diencephalic dysfunction), central neurogenic hyperventilation (midbrain/upper pons), apneustic (mid/lower pons), cluster (lower pons/upper medulla), ataxic/Biot (medulla), agonal gasping (severe medullary hypoxia, early cardiac arrest), cold-shock gasp (sudden cold immersion, first 1-3 min), apnea.
- T0: breath-resolved pleural pressure and lung volume; inspiratory/expiratory timing; capnogram from alveolar PCO2 and dead space.
- Cord injury: complete above C3 gives apnea; C3-C5 partial phrenic loss; C5 to T11 loses intercostals, giving diaphragmatic (abdominal) breathing with paradoxical chest motion.

### 9.4 Gas exchange and O2 transport
- Alveolar gas equation with barometric pressure from altitude: `PAO2 = FiO2·(Patm − 47) − PaCO2/0.8`.
- PaO2 from PAO2 with shunt and V/Q mismatch. `PaCO2 = 0.863·VCO2/VA` (VCO2 mL/min STPD, VA L/min BTPS).
- SaO2 from Severinghaus 1979 with temperature, pH, and PCO2 shifts. Displayed SpO2 adds probe behavior (poor perfusion or cold periphery degrades signal; 10-30 s lag).
- `CaO2 = 1.34·Hb·SaO2 + 0.003·PaO2` (mL O2/dL). `DO2 = CO·CaO2·10`.
- VO2 = BMR-based × temperature effect (~7%/°C) × shivering (up to ~3-5x basal) × seizure × agitation × sympathetic. Regional DO2 vs demand gives tissue oxygenation for brain, heart, kidney, gut, muscle.

### 9.5 Metabolism and acid-base
- O2 debt when DO2 falls below a critical threshold (~4-8 mL O2/kg/min; data) produces lactate; hepatic clearance scales with splanchnic perfusion.
- `pH = 6.1 + log10(HCO3 / (0.03·PaCO2))`; lactic acid consumes HCO3; base deficit derived.
- Potassium: shifts with pH; release from crush and rhabdomyolysis, reperfusion after tourniquet release, stored blood, cell death. Hyperkalemia raises rhythm hazards and peaks T waves in synthesized ECG.
- Glucose: stress hyperglycemia from catecholamines; consumption by shivering and seizures; hypoglycemia lowers seizure threshold and consciousness and causes sweating and tremor.
- Ionized calcium: citrate in transfused products lowers iCa; hypocalcemia lowers contractility and coagulation; corrected by calcium.

## 10. Neurological model

### 10.1 Intracranial dynamics
- Volumes: brain tissue + edema (per region), cerebral blood volume (responds to PaCO2, autoregulation, venous outflow, head elevation), CSF (displaced first), hematomas (epidural, subdural, subarachnoid, intraparenchymal) with side and location.
- Spaces: supratentorial L, supratentorial R, infratentorial. ICP per space from an exponential pressure-volume relationship (Marmarou-type) with partial communication; inter-space gradients drive herniation.
- Herniation: subfalcine, uncal L/R, central transtentorial, tonsillar. Each has progression 0..1 driven by gradients and time.
- CPP = MAP − ICP. Autoregulation holds CBF roughly constant across a MAP range (lower limit is a trait; impaired in proportion to TBI severity). CO2 reactivity: hyperventilation lowers CBV and ICP but risks ischemia. Head elevation 30° lowers ICP modestly; venous obstruction (tight collar, neck rotation) raises it.
- Hematoma growth: arterial sources (middle meningeal artery, epidural) grow faster; venous sources (bridging veins, subdural) slower; growth slows as local pressure rises and with coagulation competence.
- References: Ursino and Lodi 1997; Marmarou 1978.

### 10.2 Brain regions
Regions: cortex L, cortex R (with lobe weights for frontal, parietal, temporal, occipital, and dominant-hemisphere language areas), subcortical motor pathway (internal capsule/basal ganglia) L/R, diencephalon (thalamus, hypothalamus), midbrain, pons, medulla, cerebellum L/R.

Per region: `perfusion (fraction of normal CBF), o2_status (0..1), energy_reserve, dysfunction_reversible (0..1), damage_irreversible (0..1), edema, compression (from herniation), excitability, function (0..1, derived)`.
- Function = (1 − damage) × (1 − reversible dysfunction) × oxygenation/perfusion factor × compression factor × drug depression × concussion depression × postictal depression × temperature factor.
- Ischemia tolerance: cortex least tolerant (irreversible damage begins after ~4-6 min of no flow at normothermia), brainstem more tolerant; hypothermia extends tolerance.
- Herniation compresses regions in rostro-caudal order: central (diencephalon, midbrain, pons, medulla); uncal (ipsilateral CN III and midbrain first); tonsillar (medulla directly).

### 10.3 Consciousness
- Arousal = f(ascending reticular activating system: upper pons and midbrain tegmentum; thalamus/diencephalon; drugs; metabolic state: hypoglycemia, hypercapnia, hypoxia, hypothermia, acidosis; postictal; concussion).
- Awareness = f(bilateral cortical function; at least one hemisphere required).
- Derived level: alert, confused, drowsy, obtunded, stuporous, comatose. AVPU derived.
- Agitation and combativeness from hypoxia, hypoglycemia, TBI, ketamine emergence, pain.

### 10.4 Glasgow Coma Scale (computed)
Computed for a given stimulus (spontaneous, voice, pressure) during an exam, and continuously as "expected GCS on exam" for display.
- E: 4 spontaneous, 3 to voice, 2 to pressure, 1 none. NT if eyes are swollen shut.
- V: 5 oriented (arousal + bilateral cortex + language area), 4 confused, 3 inappropriate words, 2 incomprehensible sounds, 1 none. "T" if intubated or cric'd. Dominant-hemisphere language damage lowers V independent of arousal.
- M (best across limbs): 6 obeys, 5 localizes, 4 normal flexion/withdrawal, 3 abnormal flexion (decorticate), 2 extension (decerebrate), 1 none. NT if pharmacologically paralyzed or if no limb is testable (complete high cord injury); record the rule chosen in DECISIONS.md.
- Per-limb motor response is stored (hemiparesis, asymmetric posturing).
- Per-limb response rules:
  - Obeys: awareness + arousal + intact contralateral cortex and motor pathway + intact cord and nerves to that limb.
  - Localizes: moderate arousal, contralateral cortex partly functional.
  - Withdrawal: cortex depressed, subcortical pathways intact.
  - Decorticate (abnormal flexion): contralateral hemisphere, internal capsule, or diencephalic dysfunction with midbrain (red nucleus level) functional.
  - Decerebrate (extension): midbrain/upper pons dysfunction with lower pons/medulla (vestibular nuclei) functional.
  - None/flaccid: lower pons/medulla dysfunction, cord injury above the limb's segments, peripheral nerve loss, deep sedation or paralysis, severe hypothermia.
- Thresholds and blending in `data/thresholds/neuro.json`. GCS ≤ 8 sets `airway_reflexes_at_risk`.

### 10.5 Concussion and diffuse injury
- Head kinematics from blunt, blast, and fall events (12.3): peak linear acceleration (g), angular acceleration (rad/s²), duration; HIC15 computed.
- Concussion: functional depression without structural damage. Brief LOC (seconds to minutes), confusion (V4), amnesia flag, vomiting hazard, dizziness and ataxia (cerebellar depression), headache (pain input), slowed responses. Decays over minutes to hours.
- Diffuse axonal injury: high angular acceleration gives prolonged coma via widespread dysfunction with modest ICP.
- Cortical contusion: coup and contrecoup locations; edema growth over hours; seizure risk.
- The lucid interval must emerge naturally: concussion LOC resolves, then an expanding epidural hematoma causes deterioration.

### 10.6 Eyes and pupils (per eye)
State: `pupil_mm, light_reflex (0..1), reflex_latency_s, consensual, gaze_yaw_deg, gaze_pitch_deg, conjugate, abduction_limit (CN VI), adduction/elevation/depression limits (CN III, IV), lid_aperture (0..1), ptosis, nystagmus {axis, amp_deg, freq_hz, fast_dir}, roving {amp_deg, period_s}, blink_rate, corneal_reflex, oculocephalic_reflex, periorbital_swelling, subconjunctival_hemorrhage`.

Pupil size = f(sympathetic tone, parasympathetic via CN III, ambient light, drugs, local lesions).

| Condition | Pupils |
|---|---|
| Normal, alert | 3-5 mm, brisk, light-dependent |
| Pain, fear, sympathomimetic, early hypoxia | larger, reactive |
| Diencephalic dysfunction, metabolic coma | small (~2-3 mm), reactive |
| Uncal herniation (CN III compression) | ipsilateral dilation, sluggish then fixed; later eye down-and-out with ptosis |
| Midbrain lesion | mid-position (~4-6 mm), fixed |
| Pontine lesion | pinpoint (~1 mm), reactive under magnification |
| Opioids | pinpoint, reactive; reversed by naloxone |
| Severe hypoxic-ischemic injury, death | dilated or mid-position, fixed |
| Horner syndrome (cervical sympathetic chain, carotid injury, C8-T1) | ipsilateral miosis, mild ptosis, facial anhidrosis |
| Severe hypothermia | sluggish, may be dilated |
| Generalized seizure | dilated during event |
| Ketamine | normal to dilated, nystagmus |

Gaze rules:
- Alert: saccades and fixations toward salient targets (camera/medic, sound source), smooth pursuit, normal blinks.
- Drowsy: slow drifts, heavy lids, long blinks.
- Light coma with intact brainstem: slow horizontal roving.
- Destructive hemispheric lesion: deviation toward the lesion. Seizure: deviation away from the seizing hemisphere, with jerks. Pontine lesion: deviation away from the lesion.
- CN VI palsy (false localizing sign of raised ICP): affected eye fails to abduct. CN III palsy: down-and-out.
- Nystagmus: cerebellar or vestibular injury, ketamine, intoxication. Ocular bobbing: pontine lesion.
- Penlight assessment produces animated constriction with latency, plus consensual response, from CN II/III integrity.
- Oculocephalic (doll's eyes) test: allowed only without cervical instability (otherwise logged as unsafe and refused). Intact brainstem: eyes counter-rotate.

### 10.7 Seizures
- Per-cortex excitability from contusion, intraparenchymal or subarachnoid blood, hypoxia, hypoglycemia, hyperthermia, drug toxicity, trait threshold; reduced by benzodiazepines.
- State machine: none, focal (contralateral clonic activity; awareness may be preserved), bilateral tonic-clonic (tonic 10-30 s with apnea or hypoventilation; clonic 30-120 s with jerk frequency slowing from ~3-4 Hz to under 1 Hz before stopping), postictal (depressed consciousness for minutes to hours; possible Todd paresis). Status epilepticus: seizure over 5 min or recurrence without recovery.
- Effects: raised cerebral and muscle O2 consumption, hypoxemia in the tonic phase, lactic acidosis, hyperthermia, ICP rise, tachycardia, hypertension, aspiration risk, tongue bite and incontinence flags.
- Distinguish in signs: convulsive syncope (brief irregular myoclonic jerks during global hypoperfusion; stops when perfusion returns), post-hypoxic myoclonus, decerebrate spasms (extensor episodes triggered by stimulation).
- Jerk onset events are generated in L2 from seizure phase and the presentation RNG.

### 10.8 Spinal cord and peripheral nerves
- Cord segments C1-S5 with integrity and complete/incomplete classification. Below the level: motor loss (flaccid acutely), sensory loss (no pain from those regions; affects pain and withdrawal), loss of sympathetic outflow if at or above ~T6, producing neurogenic shock (hypotension with bradycardia or absent tachycardia, warm dry pink skin below the level, impaired shivering and sweating below the level). Respiratory effects per 9.3.
- Unstable spinal fractures: handling without spinal motion restriction carries a data-driven probability of worsening cord injury.
- Peripheral nerves: conduction loss produces limb-specific deficits (radial: wrist drop; ulnar: clawing; median: weak grip and thumb; common peroneal: foot drop; sciatic; femoral). Causes: transection by wound track, stretch from fracture or dislocation, compartment syndrome, tourniquet time (neurapraxia after ~2 h).

## 11. Autonomic, pain, thermal, musculoskeletal, skin

### 11.1 Autonomic integration
- Sympathetic tone (0..1+; circulating catecholamines have a slower time constant) from: baroreflex (MAP and pulse pressure error), chemoreflex (hypoxia, hypercapnia, acidosis), pain, fear (conscious only), hypoglycemia, cold, hypovolemia, seizure, Cushing response (falling medullary perfusion: hypertension with widened pulse pressure, reflex bradycardia, irregular respiration).
- Parasympathetic tone: baseline vagal, baroreflex, vasovagal events (trait-dependent; triggered by pain, sight of blood when conscious, sudden upright posture in hypovolemia; bradycardia, vasodilation, syncope), Cushing bradycardia.
- Effects: HR, contractility, venous tone (recruits unstressed volume), arterial resistance per bed (skin and splanchnic constrict first; brain and heart spared), sweating (sympathetic cholinergic), pupil dilation, piloerection, fine tremor, glycogenolysis.
- Cord injury removes sympathetic effects below the level; Horner removes them from the ipsilateral face.

### 11.2 Pain
- Nociceptive input per structure = damage × pain_weight (fractures, open wounds, partial-thickness burns, compartment syndrome very high; full-thickness burn centers low; visceral moderate and poorly localized) × movement factor (handling, unsplinted fracture) × sensory pathway intact (cord, peripheral nerve).
- Perceived pain = input × arousal × (1 − analgesia) / trait tolerance. Ketamine dissociation lowers expression more than input.
- Effects: sympathetic drive, RR, splinting (shallow breathing with rib fractures), guarding, vocalization, grimace, agitation.

### 11.3 Thermal
- Segments: head, trunk, arms L/R, legs L/R; core and shell node each, plus central blood (simplified Stolwijk/Gagge style).
- Production: basal metabolism (temperature-dependent), shivering, seizure, agitation, drugs.
- Loss: convection (wind), conduction (ground contact by pose; immersion), radiation, evaporation (sweat, wet clothing, rain), respiration, open wounds and burns (evaporative), cold IV fluids and blood products.
- Insulation: clo values per covering; wet clothing loses most insulation. Interventions: remove wet clothing, dry, blanket, hypothermia prevention kit, ground insulation, active warming, warmed fluids.
- Shivering intensity (0..1) = f(core and skin temperature errors) × capacity. Capacity falls with energy depletion (glucose/glycogen proxy), hypoxia, shock severity, sedatives and opioids, cord injury below the level, and core temperature below ~32 °C (ceases around 30-32 °C).
- Display labels: hypothermia stages (Swiss HT I-IV). Effects: reduced consciousness, bradycardia, arrhythmia hazard, coagulopathy, left-shifted O2 curve, slower drug clearance.
- Hyperthermia: sweating, cutaneous vasodilation (flushing), tachycardia; heat stroke when core exceeds 40 °C with CNS dysfunction (confusion, seizures); sweating may stop late.
- Cold water immersion: cold shock gasp and hyperventilation (1-3 min), then progressive motor failure, then hypothermia.

### 11.4 Musculoskeletal
- Fractures from injury events (section 12). Effects: pain, deformity (angulation, shortening, rotation in signs), loss of limb function, bleeding into tissue (8.7), and risk to adjacent vessels and nerves when displaced (supracondylar humerus: brachial artery, median nerve; knee dislocation: popliteal artery, peroneal nerve; posterior hip dislocation: sciatic nerve; pelvic ring: internal iliac branches and venous plexus). Open fractures expose bone.
- Ribs and flail chest per 9.2. Skull: linear, depressed (may tear a dural sinus or contuse cortex), basilar (CSF leak flag; periorbital and mastoid ecchymosis develop over hours to days with data-driven onset, so often not visible within 6 h).
- Spinal column stability per region; handling rules per 10.8.
- Joints: ligament grades and dislocations (abnormal resting angle, lost motion).
- Muscle compartments: pressure rises from bleeding, edema, reperfusion. Perfusion pressure = DBP − compartment pressure; below ~30 mmHg accrues ischemia dose, first nerve dysfunction, then muscle necrosis; myoglobin and K+ release; crush syndrome on decompression.
- Tourniquet: occludes when cuff pressure exceeds limb arterial pressure. A loose tourniquet that occludes only veins increases bleeding. Time under tourniquet accrues ischemia dose; release produces a reperfusion load.

### 11.5 Skin (per region)
- Perfusion (regional flow × vasomotor tone), temperature (shell node), cyanosis (capillary deoxyhemoglobin above roughly 5 g/dL; less visible when anemic), pallor (vasoconstriction × anemia), mottling (severe shock, knees first), flush (vasodilation: heat, neurogenic below level, some drugs), sweat rate and wetness, goosebumps, capillary refill time (from perfusion and temperature), burns (depth map, TBSA), contusions (early swelling and redness, darkening over hours), abrasions, lacerations.
- Log descriptors: warm/cool/cold; dry/moist/diaphoretic; pink/pale/ashen/cyanotic/mottled/flushed; clammy = moist + cool + pale.

## 12. Injury system

Injuries are Commands that create `DamageRecord`s on structures, `Wound`s on skin, `BleedSite`s, and side effects (pneumothorax, hematomas, concussion state). Stochastic elements use the patient's injury RNG stream.

### 12.1 Penetrating
- Presets (data): common handgun and rifle calibers, shotgun pellets and slug, fragment classes (small, medium, large by mass), blades (length, width). Parameters: mass, velocity, diameter, construction (FMJ, expanding, frangible), yaw onset depth, fragmentation tendency.
- Input: entry point (tap raycast mapped to rest-pose body frame, or scenario coordinates), direction (default inward along the surface normal; user-dragged; or from a shooter position), current pose.
- Track: march the ray through the spatial index. At each structure, compute energy deposition from a simplified wound profile (Fackler style): permanent cavity diameter vs depth, temporary cavity scaled by velocity and yaw/expansion state; tissue vulnerability (inelastic: liver, spleen, brain, kidney, damaged by temporary cavity; elastic: lung, muscle, bowel, tolerant). Bone hits may deflect the track, comminute, and create secondary fragments. Exit if energy and geometry allow; exit wound size from yaw/expansion state.
- Effects by structure: vessels create bleed sites (conductance from lumen damage); nerves lose conduction; lungs get hemopneumothorax and possibly a one-way leak; heart gets tamponade or exsanguination; brain gets contusion, hemorrhage, and immediate regional damage along the track.
- Stab: low energy, track length capped by blade length, damage confined to the permanent track.

### 12.2 Blast
- Input: charge size (TNT-equivalent kg), position relative to patient, enclosed flag, patient pose and orientation, simple cover flag.
- Scaled distance `Z = R / W^(1/3)`. Peak incident overpressure and impulse from a Kingery-Bulmash style fit (coefficients in data); reflection/enclosure multiplier.
- Primary: tympanic membrane rupture (flag), blast lung, bowel contusion or perforation, mild TBI component, traumatic amputation at very high loading.
- Secondary: fragment count, mass, velocity distributions (data); hits sampled by exposed silhouette area for pose and distance; each hit is a penetrating injury.
- Tertiary: displacement by blast wind, then blunt impact (12.3) with head kinematics.
- Quaternary: flash burns to exposed skin by proximity; inhalation flag.

### 12.3 Blunt and falls
- Input: impact location and direction with impactor (energy, contact area, mass), or fall (height, surface, landing orientation: feet, back, side, head).
- Compute peak force and acceleration; distribute load along simplified paths (feet → tibia/femur → pelvis → spine; lateral → ribs/pelvis; head → skull/cervical spine).
- Per-structure injury probability from tolerance curves (data): fracture thresholds; rib fracture count vs chest deflection; solid organ laceration vs regional acceleration; pulmonary contusion; aortic isthmus injury at high deceleration; cervical spine under axial load and flexion; head kinematics → skull fracture, concussion, contusion, hematoma probabilities (HIC15, angular acceleration).
- Crush: load over time on a limb or the torso; muscle compartment injury, rhabdomyolysis, compartment syndrome; traumatic asphyxia optional.

### 12.4 Environmental
- Cold and heat: set environment fields; thermal model handles the rest. Immersion triggers cold shock.
- Burns: source (flame, contact, flash, scald), regions, temperature and duration; depth via the Henriques-Moritz damage integral `Ω = ∫ A·exp(−Ea/(R·T)) dt` with partial/full-thickness thresholds in data. Outputs: depth per skin region, TBSA, inhalation injury flag (enclosed fire, facial burns) with progressive airway edema, burn shock via capillary leak over hours, evaporative heat and fluid loss, pain by depth.

### 12.5 Wound record
`Wound`: `id, surface_point, normal, region, kind (entry|exit|laceration|abrasion|avulsion|amputation|burn|open_fracture), size_mm, structures_hit, bleed_site_ids, dressing_state, visible_bone`.

## 13. Interventions (full kit)

Definitions are data (`data/interventions/*.json`): `id, name, category, target (patient|region|wound), preconditions, duration_s, success_model, effects (state modifiers), complications, removal_effects`. The engine applies effects at completion time. Time keeps running while an intervention is in progress.

| Category | Interventions |
|---|---|
| Hemorrhage | direct pressure, wound packing (plain, hemostatic), pressure dressing, limb tourniquet (placement: high-and-tight or 5-7 cm above wound; tightness: venous-only, partial, occlusive; loosen/convert/remove), junctional tourniquet, pelvic binder |
| Airway | head-tilt/chin-lift, jaw thrust, recovery position, suction, NPA, OPA (gag and vomit if reflexes present), supraglottic airway, endotracheal intubation (difficulty trait), surgical cricothyroidotomy |
| Breathing | vented chest seal, non-vented chest seal (can convert open to tension), needle decompression (site options; success depends on needle length vs chest wall thickness and kinking), finger thoracostomy, chest tube (drains air and blood; output measurable), oxygen (nasal cannula, non-rebreather), BVM ventilation (rate and tidal volume settable; over-ventilation lowers PaCO2 and venous return) |
| Circulation | IV and IO access (time, success), crystalloid (NS, LR), whole blood, PRBC, plasma, platelets, calcium, TXA, fluid warmer on/off |
| Head injury | head elevation 30°, collar loosening, hypertonic saline, mannitol, controlled hyperventilation |
| Hypothermia | remove wet clothing, blanket, hypothermia prevention kit, ground insulation, active warming |
| Musculoskeletal | splint, traction splint (femur), sling, joint reduction attempt, cervical collar, spinal motion restriction, log roll |
| Burns | cooling (time-limited benefit; hypothermia risk), dry dressing, fluid resuscitation |
| Cardiac arrest | CPR (rate and depth quality parameters; output roughly 20-30% of normal CO at good quality), AED/defibrillation, epinephrine |
| Drugs | section 13.1 |
| Assessment | pulses (radial, femoral, carotid; presence depends on local systolic pressure with noise), capillary refill, GCS exam (voice then pressure stimulus; triggers visible motor response), penlight, breath sounds per side, chest inspection, palpation (tenderness, crepitus, deformity; triggers pain response), log-roll exam, oculocephalic test |
| Handling | move patient (drag, carry, roll, sit up): may dislodge clots, worsen unstable fractures and cord injury, trigger pain, raise VF risk in severe hypothermia |

Every intervention has plausible failure modes (wrong site, wrong tightness, misplaced tube, kinked needle) driven by data and RNG. The inspector always shows the true outcome.

### 13.1 Pharmacology
- PK: two-compartment model with effect site (ke0) per drug; routes IV, IO, IM, IN, oral transmucosal; clearance reduced by hypothermia and hepatic hypoperfusion.
- PD: Emax/Hill effects on named targets (sedation, analgesia, respiratory drive, HR, contractility, vascular tone, seizure threshold, fibrinolysis, pupil size, nystagmus, nausea, neuromuscular block).
- Minimum table: morphine, fentanyl (IV, transmucosal), ketamine (analgesic and dissociative ranges; nystagmus; largely preserved airway reflexes and drive; emergence agitation), midazolam, naloxone, ondansetron, TXA, calcium chloride and gluconate, epinephrine (arrest and push-dose), atropine, hypertonic saline (3%, 23.4%), mannitol, dextrose, rocuronium, succinylcholine (paralysis removes motor signs and drive; K+ effect), amiodarone.
- Dose presets follow publicly available TCCC guidelines where they exist; cite in `data/SOURCES.md`.

## 14. Signs layer (L2)

`frame = present(patient, t, detail_level, presentation_rng)`. Pure.

### 14.1 Sign derivation (minimum)

| Sign | Driven by | Rule sketch |
|---|---|---|
| Decorticate posture | per-limb response = abnormal flexion | arms adducted, elbows, wrists, fingers flexed onto chest; legs extended, internally rotated, ankles plantar flexed; stimulus-elicited at moderate depression, spontaneous when worse |
| Decerebrate posture | per-limb response = extension | arms adducted, elbows extended, forearms pronated, wrists flexed; legs extended, plantar flexed; neck extension; opisthotonus at extreme; episodic spasms on stimulation |
| Flaccid | none | zero tone, limbs follow gravity |
| Hemiparesis | contralateral cortex or motor pathway, cord, nerve | affected limbs low tone, no purposeful motion; optional facial droop |
| Seizure motion | seizure phase + jerk events | tonic: sustained stiffening, jaw clenched, apnea; clonic: rhythmic jerks slowing over time, head version away from focus, eye deviation; focal: contralateral limb/face only |
| Shivering | thermal shivering intensity | fast tremor (~8-12 Hz) in waxing/waning bursts, trunk and proximal limbs, teeth chattering, arms hugged to chest if conscious |
| Adrenergic tremor | catecholamines, hypoglycemia | fine fast tremor of hands |
| Myoclonus | convulsive syncope, post-hypoxic | brief irregular jerks |
| Agonal movements | arrest, terminal states | sporadic gasps with jaw and neck motion |
| Cold sweat, clamminess | high sweat rate + low shell temperature + vasoconstriction | wet sheen + pale tint; log "cool, pale, diaphoretic" |
| Pallor, cyanosis, mottling, flush | 11.5 | per-region shader channels; cyanosis first at lips and nail beds |
| Gasping | agonal pattern, cold shock, air hunger | discrete gasp events: jaw drop, neck extension, chest heave, sound |
| Breathing | pattern, RR, VT, per-side excursion | chest/abdomen motion per side; paradoxical segment; see-saw with obstruction; accessory muscle use; conscious dyspneic patient tries to sit up (tripod) |
| Eye movements | 10.6 | per-eye gaze, pupil, lids, nystagmus, roving, blinks |
| Face | pain, consciousness, nausea | grimace, slack jaw, eyes squeezed shut, lip cyanosis |
| Behavior | consciousness, pain map, fear, hypoxia | conscious: clutch wound, curl, writhe, rock, try to rise or crawl, push away (combative); intensity falls with consciousness |
| Vomiting | nausea hazard (concussion, ICP, opioids, pain) | event; head turn if able; aspiration if unprotected and supine |
| Speech | GCS V + airway + dyspnea + pain + content flags | captions (14.4) |
| Sounds | airway state, pattern, pain | stridor, gurgling, snoring, moaning, screaming, coughing |
| Periorbital ecchymosis | basilar skull fracture, time | fades in with data-driven onset |
| Deformity | fractures, dislocations | angle offsets at fracture site; shortening and external rotation for femoral fractures |
| Abdominal distension | peritoneal blood volume | abdominal scale |
| Tracheal deviation, JVD | tension pneumothorax, tamponade, CVP | neck offsets; jugular bulge (absent if hypovolemic) |
| External bleeding | bleed rate, character, cardiac phase | arterial: spurts synced to beats; venous: steady flow; ooze; ground pool grows with cumulative external loss |

### 14.2 PresentationFrame (versioned: `frame_version`)
Top level: `patient_id, t, tier, status, vitals, gcs, avpu, consciousness, pupils, eyes[2], skin{region}, wounds[], bleeding[], devices[], pose, motor, breathing, face, behavior, audio, captions[], findings[], events[]`.
- `vitals`: HR, rhythm label, SBP, DBP, MAP, SpO2 + signal quality, RR, EtCO2, core temp, glucose; labs only at inspector detail.
- `motor`: base pose; per-limb mode enum and tone; per-joint target overrides (degrees) using a documented joint list with standard humanoid rig names; tremor channels per body region `{amp, freq_hz, regularity, burstiness}`; discrete motor events (jerk, gasp, spasm, startle) with timestamps.
- `breathing`: phase (0..1) or breath events, per-side excursion, abdominal ratio, paradox flags, effort.
- `eyes[i]`: fields from 10.6.
- `skin{region}`: `pallor, cyanosis, mottling, flush, sweat, wetness, goosebumps, temp_label, burn_depth, bruises[]`.
- `bleeding[]`: `wound_id, rate_ml_min, character, pulse_phase`.
- `audio`: continuous layers with intensities (breath type, vocalization) and discrete events.
- Detail levels: `full` (focused patients, up to 30 Hz), `mini` (roster: vitals, triage color, status, 2 Hz), `inspector` (full + internal state, on request).

### 14.3 Waveforms
- T0: sampled from pulsatile and breath-resolved state.
- T1/T2: synthesized from mean state. ECG via a dynamical PQRST generator (McSharry et al. 2003) parameterized by rhythm, HR, and morphology changes (peaked T with hyperkalemia; optional J waves with hypothermia). Arterial and pleth from HR, SBP/DBP, perfusion, estimated respiratory variation. Capnogram from EtCO2 and RR.
- Delivered as Float32 chunks at 125 Hz for focused patients only.

### 14.4 Speech captions
- Templates in `data/signs/speech_templates.json`, keyed by verbal level and content flags: pain location, dyspnea, cold, thirst (hypovolemia), nausea, fear or sense of doom (severe shock), numbness or paralysis, vision complaints, repetitive questioning and amnesia (concussion).
- V5: coherent complaints and answers to assessment questions. V4: wrong answers, repeated questions. V3: random words. V2: moans and groans. V1: nothing. Dyspnea shortens phrases; airway fluid adds gurgle; intubated: nothing.

### 14.5 Causal explainer
- Key derived variables are computed as sums/products of named terms. In explain mode (focused patients), term values are kept in `ExplainBuffer`.
- Threshold crossings (data-defined: GCS components, pupils, posture, rhythm, SpO2, MAP, shock class, hypothermia stage, seizure state, herniation stage, bleed rates) create log events storing the top 3 contributing terms and their upstream variables.
- `explain(var)` returns a causal chain up to 4 levels, for example:
  `GCS M 6 to 3 (decorticate, left limbs) | right hemisphere function 0.34 | perfusion 41% | CPP 38 mmHg | ICP 41 mmHg | right epidural hematoma 62 mL, +1.1 mL/min | right middle meningeal artery laceration (injury #3, t=00:02:14)`.

## 15. Interfaces (L3)

### 15.1 Commands
JSON-serializable: `{t, type, patient_id, params}`. Types: `spawn, despawn, focus, injure, treat, give_drug, assess, set_env, set_pose, move_patient, time (pause|speed|step|run_until), snapshot, restore, explain, set_config`. Validation at L3 returns structured errors.

### 15.2 Python API
`World.create(seed, config)`, `world.submit(cmd)`, `world.advance(dt)`, `world.frame(patient_id, detail)`, `world.snapshot()`, `World.restore(blob)`, `world.state_hash()`.

### 15.3 Text REPL (playable text-only game; must work in Termux)
`python -m traumasim repl [--seed N] [--scenario file]`. Minimum commands:
`spawn [n] [template]`, `list`, `focus <id>`, `injure <id> gsw <caliber> at <region|x,y,z> dir <...>`, `injure <id> stab ...`, `injure <id> blast <kg> at <m> [dir]`, `injure <id> fall <m> <surface> <orientation>`, `injure <id> impact ...`, `injure <id> burn ...`, `env ...`, `treat <id> <intervention> [params]`, `give <id> <drug> <dose> <route>`, `assess <id> <kind>`, `status <id>`, `watch <id>` (live text monitor with ASCII trends, 2 Hz redraw), `speed <x>`, `pause`, `step <s>`, `run until <condition>`, `explain <id> <var>`, `log [filter]`, `save <file>`, `load <file>`, `help`.

### 15.4 Scenario files
- JSON; YAML accepted if PyYAML imports. Schema: `schemas/scenario.schema.json`.
- Fields: `name, description, seed, environment, patients (template or explicit demographics), timeline [{t, command}], assertions [{t | t_range, patient, variable, op, value | range}]`.
- Runner: `python -m traumasim run scenario.json [--report out.md] [--csv out.csv]`. Assertions make scenarios the validation suite.

### 15.5 Batch and bench
- `python -m traumasim batch scenario.json --runs N --vary-seed` writes CSV and summary statistics (numpy allowed).
- `python -m traumasim bench` prints µs per patient-step by tier and subsystem.

## 16. Validation

### 16.1 Unit and property tests (pytest)
- Conservation: blood volume accounting (in body + all losses − all infusions) exact to 1e-6 mL; heat balance within tolerance.
- Bounds: no NaN/inf; volumes ≥ 0; saturations 0..1; pupils 1-9 mm; valid GCS components.
- Determinism: same seed + command log gives identical `state_hash` at t = 1 h within one runtime. Snapshot, restore, continue equals an uninterrupted run.
- Stability: T2 stable for dt in {0.1, 0.5, 1, 2, 5} s; T0 stable at 200 Hz across parameter sweeps.
- Tier parity: T0 vs T2 within MAP ±10%, HR ±10%, CO ±15%, time-to-arrest ±15% on shared scenarios.
- Promotion/demotion round trips conserve volume exactly and keep MAP within 5% across the transition.
- RNG: xoshiro128** and splitmix32 reference vectors.

### 16.2 Reference scenarios (`scenarios/reference/`, each with assertions)
Ranges are deliberately broad. Source each in `data/SOURCES.md`.

| # | Scenario | Key assertions |
|---|---|---|
| R1 | Healthy 70 kg male at rest 60 min, 20 °C | HR 55-85, MAP 80-100, RR 10-18, SpO2 ≥ 96, PaCO2 36-44, core 36.5-37.3, GCS 15, drift < 3% |
| R2 | Controlled hemorrhage to 10/25/35/45% of blood volume | HR, SBP, RR, mental status within broad ATLS class I-IV windows; shock index rising; lactate rising from class III |
| R3 | Femoral artery GSW, untreated vs tourniquet at 60 s | untreated: LOC within ~2-10 min, arrest within ~5-20 min; tourniquet: bleeding stops, survives 6 h, ischemia dose accrues |
| R4 | Venous-only (loose) tourniquet | bleeding rate exceeds the no-tourniquet rate |
| R5 | Right tension pneumothorax | SpO2 falls, HR rises, then hypotension; absent right breath sounds; tracheal deviation late; needle decompression reverses within minutes |
| R6 | Cardiac tamponade (stab) | rising CVP, narrowing pulse pressure, pulsus paradoxus in T0, PEA if untreated |
| R7 | Epidural hematoma (blunt temporal impact) | brief LOC, lucid interval with GCS 14-15, deterioration ~30-180 min, ipsilateral pupil dilates first, contralateral weakness, decorticate then decerebrate, Cushing triad, apnea if untreated |
| R8 | Severe diffuse TBI | GCS ≤ 8 immediately; ICP rises over hours; paired run with induced hypotension/hypoxia ends with lower brain function |
| R9 | Contusion-triggered seizure | focal to generalized with phase durations in range; SpO2 dips; postictal GCS depression; midazolam terminates |
| R10 | Complete C5 cord injury | diaphragmatic breathing, hypotension with HR < 80, warm skin below level, flaccid limbs, motor NT per rule |
| R11 | 5 °C, wind 5 m/s, wet clothing, after class II hemorrhage | plausible core cooling rate; shivering onset then cessation near 30-32 °C; coagulation competence falls; HPMK slows cooling |
| R12 | Cold water immersion 10 °C | cold shock gasp and hyperventilation in the first minutes |
| R13 | Opioid overdose | pinpoint pupils, falling RR and SpO2; naloxone reverses |
| R14 | Massive transfusion without calcium | iCa falls, contractility falls; corrected with calcium |
| R15 | Fixed blast charge at 2, 5, 10, 20 m | severity decreases monotonically with distance; primary blast lung only at close range |
| R16 | 5 m fall onto concrete, feet first, 200 seeds | calcaneal, tibial, spinal, pelvic fracture frequencies plausible |
| R17 | 30% TBSA partial/full-thickness burn | burn shock develops over hours without fluids; high pain in partial-thickness areas |
| R18 | Hypoglycemia | sweating, tremor, confusion, seizure risk; dextrose reverses |
| R19 | Crush release after 2 h | hyperkalemia and arrhythmia hazard on release |
| R20 | 50 patients, mixed injuries, 6 h headless | no errors; performance within 16.4 budgets |

### 16.3 Pulse comparison (optional)
`tools/pulse_compare/`: if Pulse Physiology Engine Python bindings import, run matched scenarios (R1, R2, R5, R13 equivalents), export time series, plot overlays, report RMSE and peak-timing differences. Skip cleanly when Pulse is absent. Document setup in README.

### 16.4 Performance budgets
- CPython 3.12 desktop: T2 ≤ 150 µs per patient-step; one T0 patient in real time ≤ 5% of one core.
- Phone (Pyodide, mid-range Android): 1 T0 + 49 T2 at 1x with simulation ≤ 8 ms per 33 ms frame on average and ≤ 20 ms worst case; rendering ≥ 30 fps with placeholder assets.
- Built-in perf overlay: sim ms/frame, fps, effective speed, tier counts.
- If budgets are missed, optimize in this order: algorithm, update rates, staggering, data layout. Record numbers in PROGRESS.md.

### 16.5 Web smoke test
If Node is available: a Playwright test loads the app, waits for Pyodide, spawns a patient, applies an injury, confirms frames arrive and no console errors. Otherwise write a manual checklist in `docs/`.

## 17. Web app (iteration 1)

### 17.1 Platform
- Target current Android Chrome on a mid-range phone; also desktop Chrome, Firefox, Safari. Touch-first; portrait and landscape.
- No build step to run: plain ES modules, import map, vendored pinned Three.js. Serve `web/` with any static server. Phone without a PC: `python -m http.server` in Termux, open `http://localhost:8000`. Or any static host (e.g., GitHub Pages).
- PWA: manifest + service worker caching app files, the Python package zip, and the Pyodide runtime for offline use after first load.
- Pyodide: pin one version in `web/js/config.js`; load in a module Web Worker. The core does not import numpy (fast boot). `tools/build_web.py` (pure Python) zips `traumasim/` and `data/` into `web/py/traumasim.zip`; the worker unpacks it.

### 17.2 Worker protocol
- UI to worker: Commands (15.1) plus `subscribe {patient_id, detail}`.
- Worker to UI: `ready`, `frame` (focused full frames up to 30 Hz; roster mini frames 2 Hz), `waveforms` (transferable Float32Array chunks), `events`, `explain_result`, `perf`, `error`.
- Python emits JSON strings of plain dicts; waveforms as Float32Array.
- Documented in `docs/protocol.md` with `protocol_version`. The same protocol is the contract for iteration 2 (WebSocket) and iteration 3 (Reforger replication subset).

### 17.3 Layout
- Phone portrait. Top: compact monitor strip (HR, BP, SpO2, RR, EtCO2, temp, GCS, rhythm) with one scrolling waveform; tap to expand. Center: 3D view (orbit, pinch zoom, double-tap to focus a region). Bottom sheet tabs: Tools (injure, treat, assess), Inspector, Log, Trends, Roster, Environment.
- Landscape: 3D left, panels right.
- Time bar: pause, speed chips (0.25, 1, 2, 5, 10, 30, 60), run-until menu, effective speed indicator, sim clock.

### 17.4 3D scene
- Placeholder body generated from the anatomy geometry plus a skin hull (smoothed capsule union or marching cubes, generated once and cached) on a humanoid skeleton with standard rig bone names, so a rigged glTF can replace it.
- Asset slots in `web/assets/manifest.json`: `body_skin, skeleton, organs, vessels, nerves, brain_regions, eyes, teeth_jaw, props`. Slot entry: file, format (glTF/GLB), bone-name map, structure-id map for picking and highlighting. Missing slot falls back to the procedural placeholder.
- X-ray/cutaway: skin transparent or clipped by a movable plane. Bones; arteries red and veins blue, tint shifting with flow and oxygenation, bleeding vessels highlighted; nerves yellow, dimmed when conduction is lost; organs; brain regions colored by function; hematomas and pleural air/blood as scaled volumes.
- Skin shader (custom or onBeforeCompile on MeshPhysicalMaterial): per-region uniforms for pallor, cyanosis (lips and nail beds emphasized), mottling (procedural noise mask), flush, sweat (clearcoat/roughness), wetness, goosebumps (normal noise), bruising, burns (masks by depth).
- Wounds (realistic): entry/exit decals sized by data; open fractures with protruding bone; lacerations; amputations (segment hidden, stump mesh). Blood: arterial spurt particles synced to cardiac phase and scaled by rate; venous flow streams; ground pool decal growing with cumulative external loss; dressings darken with absorbed volume.
- Devices as props attached to bones: tourniquet at its placement, chest seal, NPA, ETT, IV lines, splints, collar, blanket/HPMK.

### 17.5 Procedural animation
- Inputs come only from PresentationFrame. Joint targets blend via critically damped springs; tone sets stiffness. Flaccid limbs use a simple gravity and ground constraint (lightweight verlet allowed; no full physics engine required).
- Posturing: blend to per-limb targets (14.1) with onset speed and stimulus-triggered episodes.
- Tremor and shivering: per-region oscillators (sum of sines + noise) from frame amp/freq/regularity/burstiness.
- Seizure: tonic pose plus clonic jerks at event timestamps; head version; jaw.
- Breathing: chest and abdomen bones or morphs scaled per side by phase and excursion; paradoxical segment; gasp events.
- Eyes: separate eyeball meshes rotated per gaze; pupil scaling; lids per aperture; nystagmus as slow drift plus fast reset; roving; blinks; alert patients make saccades toward the camera.
- Face: jaw open/clench, grimace.
- Pose changes and handling animate smoothly.

### 17.6 Panels
- Monitor: ECG II, pleth, arterial (T0 or A-line flag), capnogram; numerics; alarms; pulse tone pitch falls with SpO2 (WebAudio); alarms mutable.
- Inspector: searchable structure tree (filter: damaged), compartment table (volumes, pressures, flows), blood composition, brain regions, ICP/CPP, thermal nodes, active drugs (plasma and effect-site levels), devices, wounds and bleed sites with rates.
- Causal log: chronological, severity-coded, filterable; tap to expand the causal chain; tapping a structure reference highlights it in 3D (x-ray turns on).
- Trends: selectable variables; 1 Hz history for 6 h for focused and pinned patients; pinch and scrub; "rewind to here" restores the nearest snapshot (every 60 s sim time) and re-simulates to the chosen time.
- Roster: cards for all patients with rule-based triage color, key vitals, status; tap to focus (promotes to T0).
- Environment: ambient temperature, wind, rain, immersion, ground, altitude, light.

### 17.7 Tools
- Injure: pick mechanism, tap body point (raycast to skin, mapped to rest-pose frame), set parameters (caliber, fragment class, blade length, blast kg/distance/direction, impact energy, fall height/surface/orientation, burn source/duration), drag to set direction or accept default, preview the predicted track in x-ray, confirm.
- Treat: tap region or wound, choose from interventions whose preconditions pass, set parameters (tourniquet placement and tightness, BVM rate), watch the application play over its duration.
- Assess: GCS exam, penlight, pulses, breath sounds, palpation, doll's eyes. Findings go to the log as text and trigger visible responses.

### 17.8 Audio
WebAudio synthesis: breath noise shaped by pattern and airway type (tonal inspiratory stridor, bubbling gurgle, snoring flutter, agonal gasp), moans and screams (simple formant synthesis), cough, vomiting, monitor tones and alarms. Master mute and per-layer volume.

## 18. Repository layout

```
trauma-sim/
  SPEC.md  README.md  DECISIONS.md  PROGRESS.md  pyproject.toml
  traumasim/
    core/          world.py patient.py clock.py scheduler.py rng.py units.py commands.py events.py explain.py serialize.py history.py
    anatomy/       structures.py graph.py geometry.py spatial.py loader.py mirror.py
    physio/        cardio_t0.py cardio_t2.py rhythm.py blood.py fluids.py hemorrhage.py coag.py resp.py airway.py gas.py metabolic.py autonomic.py thermal.py pain.py ischemia.py msk.py skin.py
    physio/neuro/  intracranial.py regions.py consciousness.py gcs.py seizure.py eyes.py spinal.py nerves.py concussion.py
    injury/        ballistics.py blast.py blunt.py burns.py environment.py tracks.py
    interventions/ engine.py effects.py
    pharm/         pk.py pd.py
    signs/         present.py motor.py breathing.py eyes.py skin.py voice.py audio.py waveforms.py triage.py
    io/            cli.py repl.py scenario.py batch.py bench.py protocol.py validate.py
  data/            anatomy/ circulation/ injury/ interventions/ drugs/ patients/ signs/ thresholds/ SOURCES.md
  schemas/         *.schema.json
  scenarios/       reference/ demo/
  tests/
  tools/           build_web.py anatomy_view.py plot_run.py pulse_compare/
  web/             index.html manifest.webmanifest sw.js
                   js/ (config.js main.js worker.js protocol.js scene/ ui/ audio/)
                   vendor/ assets/manifest.json py/
  docs/            architecture.md protocol.md data_format.md reforger_port_notes.md
```

## 19. Milestones (iteration 1)

| M | Deliverable | Gate |
|---|---|---|
| M0 | Scaffold, pyproject, RNG, units, clock/scheduler, commands, event log, serialization, data loader with schema validation, REPL skeleton, test harness | RNG and determinism tests pass; REPL starts |
| M1 | Anatomy data (all structures + geometry), body graph, spatial index, anatomy_view tool; injury generators (penetrating, blast, blunt/falls, burns, environment) producing damage, wounds, bleed sites | track tests (known shots hit expected structures); R15/R16 distributions plausible |
| M2 | T2 circulation, blood, fluids, hemorrhage, coagulation, averaged respiration, gas exchange, metabolism, rhythm | R1-R4, R14 pass; conservation and stability tests |
| M3 | Neuro (intracranial, regions, consciousness, GCS, eyes, seizures, concussion, cord, nerves), autonomic, pain, thermal, MSK, skin, ischemia | R7-R13, R17-R19 pass |
| M4 | T0 pulsatile circulation, breath-resolved respiration, tier promotion/demotion, speed management | R5, R6 pass in T0; tier parity tests |
| M5 | Interventions engine, full kit, pharmacology | intervention-dependent assertions in R3-R19 pass |
| M6 | Signs layer, waveform synthesis, captions, causal explainer, REPL `watch` and `explain` | text-only game playable end to end; frame schema tests |
| M7 | Web shell: worker + Pyodide + protocol, monitor, roster, time bar, log, inspector, trends, PWA | loads on phone and desktop; smoke test |
| M8 | 3D body, x-ray, skin shader, wounds and blood, procedural animation (posture, seizure, shiver, tremor, breathing, eyes, face), devices, injure/treat/assess tools, audio | visual checklist in docs verified; perf budgets met |
| M9 | Rewind, log-to-3D linking, perf tuning, docs (README with phone instructions, architecture, protocol, data format, Reforger notes), R20 | full suite green; final PROGRESS.md |

## 20. Future iterations (do not build; do not block)

### Iteration 2: PC
- `python -m traumasim serve`: native CPython backend over WebSocket with the same protocol; the web app picks worker or socket backend.
- More T0 patients, higher-resolution waveforms, desktop layouts, keyboard shortcuts.
- Real anatomy assets via a Blender conversion pipeline from Z-Anatomy or BodyParts3D (CC BY-SA: attribution and share-alike apply to those assets) or a commercial rigged human, bound to structure ids through the slot manifest.
- Possible multi-casualty triage mode.

### Iteration 3: Arma Reforger mod
- Port T2, interventions, and a signs subset to Enforce Script, loading the same JSON data.
- Map Reforger character hit zones and damage events to injury commands (entry point, direction, projectile) and body-graph regions.
- Drive character animation variables from motor, breathing, and eye channels where the engine allows; replicate a compact PresentationFrame subset.
- Parity harness: run the same scenario JSON in Python and in Workbench; compare within tolerances.
- `docs/reforger_port_notes.md` (written in M9) lists Python constructs used, their Enforce Script equivalents, and portability risks found.

## 21. Non-goals (iteration 1)
Infection, sepsis, healing beyond 6 h, pediatrics, pregnancy, multiplayer, networking, scoring, real anatomy assets, clinical accuracy claims, localization beyond English.

## 22. Assumptions made in this spec
- The phone is Android with Chrome.
- Adults 18-55 by default (configurable up to 65).
- English UI; metric internal units with a °C/°F display toggle.
- "Realistic gore" means anatomically plausible wounds and blood behavior.
