# Decisions

One line per decision: decision | reason | spec section.

- splitmix32 is the Weyl step 0x9E3779B9 followed by the murmur3 fmix32 finalizer; reference vectors generated from a C implementation | spec names splitmix32 without a canonical constant set | 4
- RNG floats use 24-bit mantissa (`u32 >> 8` / 2^24) | exactly representable in float32 (Enforce Script parity) | 4
- Sim time is an integer tick count times 10 ms; `World.t` is derived | avoids float drift; determinism | 6.1
- `World.create(seed, config, data)` takes the loaded data tables explicitly; `traumasim.api.new_world` loads them | keeps L1 free of file I/O | 3, 15.2
- Commands with a time earlier than now are applied at the next master step; commands at the same time are applied in submission order | determinism | 3
- Snapshots serialize only body structures that have been touched; untouched structures are rebuilt from data on restore | snapshot size for 50 patients and rewind every 60 s | 16.1, 17.6
- History and snapshot stores are excluded from `state_hash` | they are derived/bookkeeping, not physiological state | 16.1
- Injuries can be placed directly with the `lesion` mechanism (vessel, organ, epidural, pneumothorax, controlled_bleed, ...) | scenarios need exact, repeatable injuries independent of ballistics | 10, 15.4
- The pons is split into upper (arousal, RAS) and lower (respiratory pattern) regions | consciousness and breathing fail at different levels | 11
- Brain regions and eyes are anatomy structures for injury geometry; their function state lives in `neuro` | one geometry source, physiology kept in L1 state | 7, 11
- The REPL is turn-based (`step`, `run until`) rather than a live loop | works in Termux without threads; live `watch` arrives with M6 | 15.3
- Blast overpressure and impulse use the Kinney-Graham closed-form fits | no lookup tables; portable | 10
- Lognormal tolerance CDFs use `math.erf` | allowed import; exact and portable | 10
- T2 circulation is an implicit-Euler RC network with an algebraic heart solved by bracketed secant; the heart volume absorbs the conservation residual | stable for dt up to 5 s and blood volume accounted exactly | 8, 16.1
- Bleed sites are conductances inside the implicit circulation solve; destination back-pressure is folded in implicitly | a large bleed from a small compartment stays stable in one step; exact loss ledger | 8.3
- Extrathoracic veins collapse at the thoracic inlet (0 mmHg) and the abdominal IVC at the diaphragm (intra-abdominal pressure) as waterfalls | gives the plateau of the venous return curve; without it the heart drew blood from collapsed veins in severe hypovolaemia | 8
- Reflex outputs (sympathetic, vagal) use a linearly implicit relaxation, step divided by (1 + a G) with G from data | the baroreflex became a 2-step limit cycle at dt 5 s; fixed point and small-dt dynamics unchanged | 11.1, 16.1
- The baroreflex has no dead band | a 2% dead band let resting MAP drift 2% in an hour | 11.1
- Until M4, T0 runs the quasi-steady fast group every master tick | the pulsatile T0 model is M4 | 19
- M2 includes partial neuro (regional O2 and function, consciousness level, AVPU, GCS from level) and a minimal kit (tourniquet, IV/IO, infusions, fluid warmer, calcium, TXA) | R3, R4 and R14 in the M2 gate need them | 19
- `controlled_bleed` lesion: a fixed-rate line from the aorta, capped at a volume | R2 needs exact blood-loss fractions | 16.2
- Brain venous compartment at 13 mmHg drains through an ICP waterfall | intracranial veins collapse at ICP | 11
- Lactate comes from regional O2 shortfall plus catecholamine-driven aerobic glycolysis; lactate behind an occlusive tourniquet is held and released on removal | lactate rises from class III (R2) though global DO2 stays above critical | 9.4
- The CO2 response has a shallow hypocapnic limb and non-chemical drives raise rate more than depth | otherwise the steep CO2 slope cancels shock and pain tachypnoea | 9.2
- An acute potassium load distributes in ECF, moves into cells (tau 40 min) and is excreted (tau 6 h); ECF solutes (citrate, K, supplemental Ca) leave with the plasma part of a bleed | stored-cell potassium otherwise caused VF within 30 min of massive transfusion | 9.5
- Arterial transection spasm factor 0.25, partial laceration 0.15 | gunshot transections leave ragged ends; calibrates R3 to LOC ~8 min and arrest ~10 min | 10, 16.2
- Scenario runner: headless, patients in T2 unless focused; assertions at `t`, over `t_range` (all or any), `drift`, and `increasing`/`decreasing` across patients or times; variables by alias or dotted path | spec lists the fields but not the operator semantics | 15.4
- GCS is derived from the consciousness level and brainstem function until M3 adds focal signs | R1 asserts GCS 15 | 11
- `bench` waits 35 s before timing and counts actual patient steps | a command keeps a patient in T1 for 30 s, which would inflate T2 cost | 15.5
- A PEA patient's would-be MAP at its sinus rate is estimated each step and drives ROSC | pseudo-PEA reverses when the cause (volume, tension, tamponade) is fixed | 9.6
