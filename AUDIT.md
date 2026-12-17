# Realism audit — findings

Method: canonical combat-casualty presentations run against clinical windows
(TCCC / ATLS / Parkland), plus a treated-vs-untreated arm for each core
intervention. Every number below is measured, not estimated. Scripts that
produced them are throwaway probes; the assertions worth keeping are being
turned into tests as each item is fixed.

Severity: **P1** breaks the illusion on first contact · **P2** wrong but not
immediately visible · **P3** missing depth. Each heading carries its current
status; fixes are locked in by `tests/test_realism.py`.

Three findings below were my own measurement errors, caused by finding A, and
are marked as such rather than deleted — the fact that a wrong parameter name
reported success is the point.

---

## A. The command interface reports success for commands that never run — **P1 · FIXED**

All three of these return `{"status": 0, "message": "queued"}` and then do nothing:

| Input | What happens |
|---|---|
| `injure at:"arm_L"` (not a region id) | 0 wounds, 0 pain, patient bit-identical to uninjured |
| `injure mechanism:"burn", tbsa_frac:0.40` (wrong key; it is `tbsa`) | no burn at all |
| `treat action:"infuse"` before the IV line finishes | infusion never starts; `infused_ml` stays 0 forever |

`iv_access` takes ~117 s to complete, so an `infuse` queued behind it is
dropped with no error, ever. Three separate runs of this audit were silently
invalidated by this before it was spotted.

For a mod driven by player input this is a showstopper: the medic gets a
success tone and nothing happens.

## B. Pain produces bradycardia instead of tachycardia — **P1 · FIXED**

Measured at 10 min, supine, baseline HR ~70 (standing ~96):

| Injury | `pain.perceived` | HR |
|---|---|---|
| uninjured | 0.00 | 70 |
| GSW 7.62 chest_L (+3 rib fx) | 1.00 | 78 |
| stab, 12 cm, chest_L | 1.00 | 67 |
| fall 6 m (+3 fx) | 1.00 | 67 |
| burn 40% TBSA | 1.00 | **63** |

Maximal pain leaves HR at or below the uninjured baseline. Root cause is in
`traumasim/physio/autonomic.py`:

```python
pt = p0 - at["para_baro_gain"] * baro
```

Pain raises blood pressure, so the baroreflex error goes negative, so vagal
tone *rises* and heart rate falls. The baroreflex operating point never
resets upward under stress, so every pressor stimulus is cancelled and then
overshot. A casualty who has just been shot presents with a normal or slow
pulse — the single most visible error in the sim.

## C. The pain scale saturates immediately — **P2 · FIXED**

`pain.input` is 1.12 for a knife wound, 4.63 for a chest GSW and 60.0 for a
20% TBSA burn. All three clamp to `perceived == 1.00`. There is no gradation
at the top of the scale, so nothing distinguishes a painful wound from an
agonising one and analgesia has nothing to titrate against.

## D. Burn shock is 3–4× too slow — **P2 · FIXED**

40% TBSA full-thickness, untreated:

| t | HR | BP | blood volume |
|---|---|---|---|
| 5 min | 64 | 119/88 | 5.36 L |
| 30 min | 66 | 121/89 | 5.20 L |
| 60 min | 68 | 120/92 | 4.99 L |
| 2 h | 63 | 129/101 | 4.73 L |

630 mL lost in two hours. Parkland (4 mL/kg/%TBSA, half in the first 8 h)
implies roughly 1 L/h early for an 80 kg casualty. The capillary-leak flag
rises correctly (`f.leak` → 0.87) but the Starling/interstitial coupling
barely moves fluid: interstitial volume goes 11,365 → 11,430 mL over 2 h.
A 40% burn should be unmistakably shocky within the hour.

## E. A retained haemothorax never kills — **P2 · FIXED**

12 cm blade into the left chest (a cardiac-box wound), untreated:

| t | HR | BP | SpO2 | blood volume |
|---|---|---|---|---|
| 1 min | 66 | 109/76 | 0.88 | 5.29 L |
| 10 min | 72 | 117/93 | 0.87 | 4.87 L |
| 30 min | 79 | 118/97 | 0.86 | 4.58 L |
| 60 min | 91 | 118/98 | 0.84 | 4.28 L |

Alert, with a normal blood pressure, for a full hour. The bleed self-limits at
about 1.1 L and the casualty stabilises. Should tamponade or exsanguinate.

## F. Tension pneumothorax is unreachable through the injury path — **P1 · FIXED**

Penetrating chest trauma *does* produce pleural pathology (an earlier probe
of mine read nonexistent fields and wrongly suggested otherwise). Measured at
3 min, peak across both pleurae, 6 seeds:

| Mechanism | air | blood | chest-wall hole | pleural pressure |
|---|---|---|---|---|
| GSW 7.62 chest_L | 962–1380 mL | 184–357 mL | 564 mm² | **0.0–0.1** |
| GSW 5.56 chest_L | 947–1376 mL | 188–372 mL | 602 mm² | **0.0–0.1** |
| GSW 9mm chest_L | 1250–1503 mL | 60–111 mL | 92 mm² | **0.0–0.6** |
| stab 12 cm chest_L | 1070–1518 mL | 114–247 mL | 50 mm² | **0.1–0.9** |
| *injected lesion (what R5 tests)* | 3196 mL | 0 | 0 | **19.9** |

Every penetrating wound opens a chest-wall defect that vents, so pressure
never rises and tension physiology is unreachable from any gunshot or stab.
Only the direct lesion API can produce it. Consequently the chest seal has
nothing to act on — see J.

The hole sizes are also too large: 564–602 mm² is a 24 mm square defect from
a single rifle round.

## G. Arrest state is physiologically wrong — **P1 · FIXED**

- **`HR 40` is reported in arrested patients.** Six of seven untreated deaths
  end `arrested / comatose, HR 40`. Arrest should be asystole or a named PEA
  rhythm at 0.
- **Blood pressure goes negative**: `BP -4/-6`, `BP -31/-31`. No floor.
- **CPR + epinephrine makes things worse**: BP 1/1 → −31/−31, SpO2 0.70 → 0.04
  over 6 min of compressions.

## H. An abdominal GSW is uniformly lethal in 2.5 min — **P2 · FIXED**

5.56 to the abdomen: BP 59/51 at 60 s, dead at 2:32, 1.4 L lost in the first
minute (≈1400 mL/min — aortic). A single rifle round through the abdomen hits
a major vessel in a minority of cases; this should be the unlucky tail, not
the median outcome.

## I. Opioids cause no respiratory depression — ~~P2~~ · **NOT A DEFECT**

My error, not the model's: I gave the drug with no IV access, and finding A
meant the refusal came back as success. Re-measured with a line in place, the
dose-response is correct:

| fentanyl IV | 1 min | 3 min | 7 min |
|---|---|---|---|
| 0.1 mg | RR 12, SpO2 0.97 | RR 12, confused | RR 12, confused |
| 0.5 mg | RR 9, drowsy | RR 5, SpO2 0.89 | RR 4, SpO2 0.45 |
| 1.0 mg | RR 5, obtunded | RR 4, SpO2 0.18 | RR 0, apnoeic |

Kept as a worked example of how finding A corrupts measurement.

## J. 38 of 43 interventions are untested, and one core one does nothing — **P1 · FIXED**

The whole reference suite exercises five actions: `iv_access`, `infuse`,
`tourniquet`, `needle_decompression`, `hpmk`.

Verified treated-vs-untreated, after correcting my own action names (the kit
calls them `wound_packing` and `chest_seal(side, type)`; the names I first used
did not exist, and finding A reported them as queued):

| Intervention | Before | After |
|---|---|---|
| tourniquet (femoral GSW) | works — 2408 → 747 mL | unchanged |
| needle decompression (tension PTX) | works — HR 154 → 72 | unchanged |
| chest seal (open chest GSW) | no effect | HR 183 → 124, BP 83/73 → 121/104 |
| wound packing + pressure (groin GSW) | no effect | arrested → alert, 2365 → 1428 mL |
| transfusion (class III) | no effect | 3.79 → 5.54 L, HR 151 → 72 |

The chest seal and the transfusion were my parameter errors. Wound packing was
real, and worse than the audit first showed: `packing`, `applied_pressure` and
`hemostatic_agent` were written by the interventions engine and **never read by
the haemorrhage model**. `coag` let them speed clot formation, but a clot cannot
form against 239 mL/min of arterial flow, so direct pressure, pressure
dressings, wound packing and haemostatic gauze were all inert and the tourniquet
was the only thing in the kit that stopped bleeding. The mechanical term — held
pressure and packing raise the tissue pressure around the vessel and narrow the
tract — is now in `site_conductance`, scaled by whether the vessel can be
compressed against bone.

Intervention coverage is still the broader problem: the reference suite
exercises five actions.

## K. Blast is underpowered at range — **P3 · FIXED**

1 kg at 5 m: zero wounds, zero pain, HR 70. No blast lung, no tympanic
rupture. 5 kg at 2 m behaves correctly (LOC immediate, death 5:38).

---

## What is already right

Worth stating, because it is the part the fixes must not break:

- Untreated time-to-death is in the clinical window for 7.62 chest (8:50),
  7.62 head (5:42), 5.56 medial thigh (9:28), 7.62 groin (6:10), blast 5 kg
  at 2 m (5:38) and a 10 m fall (10:40).
- A 9 mm through the arm is survived without intervention.
- Tourniquet and needle decompression both change outcome correctly.
- Pleural air, pleural blood, chest-wall defect and pericardial blood all
  arise from real penetrating mechanisms.
- Haemorrhage is pressure-driven, so bleeding slows as MAP falls.
- Cerebral supply gating, the vertebra→cord coupling and orthostatic collapse
  (fixed earlier this session) behave correctly.

## Round 3 — posture (after the user's blood-volume milestones)

| # | Finding | Status |
|---|---|---|
| P1 | External bleed driving pressure ignored the hydrostatic column: a standing femoral transection bled at resting femoral flow (310-360 mL/min) and the casualty stood for 3.5 min | **fixed** (2044e77) — 0.9-1.1 L/min standing, down at 45-50 s |
| P2 | Starling exchange read heart-referenced capillary pressure, so standing refilled plasma at +18 mL/min instead of filtering | **fixed** (2044e77) — now -4.3 mL/min, ~360 mL at 2 h |
| P3 | Vasovagal faint rolled a flat 0.5, ignoring the sampled susceptibility trait | **fixed** (2044e77) — 27% over 150 seeds, mean trait 0.22 |
| P4 | Orthostatic filtration reaches the right 10-15% plasma plateau but over ~2 h rather than the real ~30 min | open — a single lumped interstitium cannot develop the steep local pressure rise that brakes filtration in a dependent leg |
| P5 | An untreated 40% TBSA burn left upright reaches lactate ~24 mmol/L before collapsing at 85 min | open — the oxygen debt driving it is real (splanchnic flow 0.38, pulse pressure 11), but the peak is at the extreme of what is survivable |
| P6 | limb_power ignores muscle destruction: a slug through the thigh leaves leg power at 0.97 | open |

Measured against the milestones supplied by the user (6 L total volume; hypovolemia risk at 10%; syncope in the second litre; fatal at 40-50%; femoral flow 284-353 mL/min at rest, >1 L/min when injured), the medial-thigh slug now reads: peak 0.9-1.1 L/min, postural collapse at 0.77-0.87 L (14-15%) still talking, unconsciousness at ~2.0 L (38%), death at 40-41% — across adult, adult_male and soldier templates and three seeds each.

## Round 4 — the open items, closed

| # | Finding | Status |
|---|---|---|
| C | Pain clamped at 1.0, so five of ten canonical injuries reported identical maximal pain and analgesia had no titration target | **fixed** — logarithmic compression above a knee of 0.8; a 5 cm stab / 9 mm arm / 5% burn / 40% burn read 0.35 / 0.84 / 0.92 / 0.99, and 0/2/5/10 mg of morphine give 8.4 / 8.2 / 5.3 / 2.1 |
| C2 | The sympathetic response was gated by consciousness, so a drowsy casualty mounted no tachycardia | **fixed** — autonomic drive follows `pain.nociception` (ungated); fear and the vasovagal trigger still follow perceived pain |
| H | Every bullet aimed at a region retraced one identical track: every 5.56 at the abdomen hit the aorta and the SMA | **fixed** — the point of impact scatters within the aim point's radius; 7 of 20 seeds die within 30 min (1:26-17:36), the rest survive needing surgery. `scatter_m: 0` pins the geometry for scenarios and anatomical tests |
| G | CPR drove nothing in the beat-resolved tier (0/0 against a MAP in the twenties); a fresh arrest showed the pre-arrest pressure for half a minute | **fixed** — compressions are the pump and the thoracic spike reaches the arterial line (79/31 to 95/48, etCO2 20, CPP 12 to 26); with nothing ejecting the pressure is the decaying windkessel. CPR on an exsanguinated casualty reads 22/17, which is the point |
| G2 | "HR 40 in arrest" | **not a defect** — PEA is organised electrical activity, and a monitor shows its rate. The palpation exam already reports "carotid pulse: absent ... rate 0, rhythm pea" |
| E | A chest stab sat at MAP 72, confused, for eighty minutes | **fixed** — the mediastinum follows the pleural shift, so tension kills in 5:48-8:30 and needle decompression at three minutes rescues every seed |
| K | 1 kg at 5 m produced no injury at all, and a 10 kPa wave concussed everyone | **fixed** — fragments whose aim point missed the silhouette are resampled (0-3 wounds at 1 kg/5 m, 42-47 at 5 kg/2 m), and blast TBI is rolled with a 70 kPa floor |
| P4 | Orthostatic filtration reached the right plateau far too slowly | **fixed** — the capillary bed sees 0.60 of the postural column (veno-arteriolar attenuation): 10.8% of plasma at 30 min, 13.0% at 2 h, supine unchanged |
| P5 | An upright untreated 40% burn reached lactate 24 | **fixed** — hepatic clearance no longer falls as the product of flow and oxygen sufficiency (the arterial buffer response); the peak is 16 at a BP of 66/62 with oliguria, which is severe shock rather than an impossible number |
| P6 | A slug through the thigh left leg power at 0.97 | **fixed** — and the cause was worse: any muscle hit at all wrote off the whole compartment. Damage is the tract volume over the compartment volume (.22 leaves 99%, a slug 83-89%), and limb power follows the surviving bulk |

### Still open

- **Arterial lactate is slow in acute haemorrhage**: a casualty who exsanguinates in seven minutes dies with a lactate of 2.0. Production is diluted into total body water (0.5 L/kg) with a slow clearance, which is right for a steady state but underestimates the acute arterial rise, where production is in perfused tissue and distribution lags. The same kinetics are what make slow shock overshoot.
- **A casualty receiving CPR keeps breathing spontaneously**, because compressions restore enough brainstem perfusion to drive respiration. Untreated arrest goes agonal then apnoeic by four minutes, which is right; arrest itself should suppress the drive independently of perfusion.
- **Intervention coverage**: the reference suite exercises five actions of 43. Nine more are now covered by `tests/test_realism.py` (tourniquet, needle decompression, chest seal, wound packing, pressure dressing, transfusion, CPR, bag-valve-mask, opioids).

## Round 5 — the neck

Reported: *"neck shot with a slug still leaves the model standing for more than 1 minute. I would expect instant supine or instant death."*

Measured before the fix, a 12-gauge slug aimed at the neck on a standing casualty, twelve seeds: six collapsed in the first two seconds (cord transected by the permanent track) and six stood for 52-150 s with a transected common carotid, a transected vertebral artery and a cervical cord at 84-90% integrity, then went down from blood loss. Death at 2:18-4:35 or not at all.

| # | Finding | Status |
|---|---|---|
| N1 | The temporary cavity's destructive fraction was a tissue property alone (`temp_cavity_damage x (1 - elastic)`), so a 6 cm cavity counted as the same survivable stretch in a 7.8 cm thigh and in a 6 cm neck. A slug threaded between the cord and the carotid sheath | **fixed** — damage scales with how much of the part's cross-section the cavity fills (`confined_cavity_knee` = half the local hull radius). All twelve seeds are supine within 0.5 s; ten of twelve die inside seven minutes; the thigh natural history and the chest are unchanged seed for seed, and a 9 mm at the same point still leaves two of eight alive at ten minutes |
| N2 | `damage_cord` jumped straight to the recovered deficit, so a cord at 45% integrity left 44% of leg power — above the 35% needed to stand | **fixed** — spinal shock: conduction below a fresh lesion is depressed by `min(1, dmg/0.4)` on top of the anatomical loss and decays over a day. A 60% lesion gives no leg power and immediate collapse; a 20% contusion leaves weak legs that still bear weight |

Not defects, checked while looking:

- **One carotid and one vertebral cut does not stop cerebral flow.** `cerebral_supply_frac` returns 0.675 for that, and the casualty stays conscious. That is the circle of Willis, and it is why unilateral carotid ligation is survived. What was wrong was that the slug only ever cut one side.
- **Cerebral autoregulation does not overshoot in haemorrhage.** `cbf_frac` holds 0.98-1.01 uninjured and falls to 0.89 after 1.2 L; the 1.43 seen transiently in a neck case is the post-collapse supine rebound, not a plateau.
- **The airway is already modelled.** The larynx and trachea bleed into the airway and a destroyed larynx takes the casualty to unconsciousness in ~90 s and death in ~2:20 with 73 mL of blood lost, which is an airway death rather than a haemorrhagic one.
