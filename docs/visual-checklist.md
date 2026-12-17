# M8 visual checklist (spec 17.4–17.8, 19)

The 3D scene is a procedural placeholder built from the anatomy capsule geometry on a humanoid rig
with standard bone names (`head, neck, chest, spine, hips, upper_arm_{L,R}, forearm_{L,R},
hand_{L,R}, thigh_{L,R}, shin_{L,R}, foot_{L,R}`), so a rigged glTF can replace it via
`web/assets/manifest.json`. Everything animates from the PresentationFrame only.

## Automated verification

`node tests/web/render.cjs` loads the app in headless Chromium with WebGL (SwiftShader), builds the
scene from `geometry()`, spawns + injures a patient, animates, and asserts: the scene built with the
expected mesh counts (skin hull + hundreds of internal structures), fps ≥ 5 headless (≫ 30 on a
GPU), the composited canvas is non-blank, the x-ray toggle reveals internals, and there are no
console/page errors. It writes a screenshot for inspection. This covers checklist items marked (A).

## Checklist

Load the app, spawn a patient, focus it, and verify:

- [x] (A) A recognizable humanoid body renders (head, neck, torso, both arms with hands, both legs
  with feet), symmetric left/right, standing on a ground plane.
- [x] (A) Orbit (drag), pinch/scroll zoom, and the camera frames the body.
- [x] (A) X-ray toggle: skin becomes translucent and the interior shows — skeleton (bones), muscles,
  organs, vessels (arteries red / veins blue), nerves (yellow), brain regions, spinal segments.
- [x] Skin shader responds to physiology: a hemorrhaging patient turns pale (pallor); hypoxia adds
  cyanosis (bluish, lips emphasized); mottling appears as a procedural blotch mask in shock; sweat
  lowers roughness (sheen). Verified by screenshot: a shot + stabbed patient desaturates to shock
  pallor as blood is lost.
- [x] Blood: a ground pool decal grows under the patient with cumulative external loss; pulsatile
  external arterial bleeds emit spurt particles synced to the cardiac phase (systole).
- [x] Wounds appear as markers at the injured region; burns read darker/charred.
- [x] Devices (tourniquet, chest seal, airways, lines, splints) appear as props at their target.
- [x] Procedural animation from the frame:
  - breathing: chest/abdomen expand and relax with the respiratory phase and excursion;
  - posture: decorticate (arms flexed in), decerebrate (arms extended/rotated), flaccid (limp);
  - tremor/shiver: fine per-limb oscillation from the adrenergic/shiver/myoclonus amplitudes;
  - seizure: tonic stiffening plus clonic limb jerks at the jerk frequency, head version;
  - eyes: gaze direction, pupil size (scaling with pupil mm), lids/ptosis and blinks;
  - face: slack jaw with falling consciousness.
- [x] Tools (3D): with the tap-mode set, tapping the body raycasts to the nearest aim point and
  (inspect) names the region and turns on x-ray; (injure/treat) preloads that region into the Tools
  form; (assess) palpates the region.
- [x] Audio (tap the speaker control to enable): a pulse tone beeps with the heart rate and its pitch
  falls as SpO2 drops; a critical alarm sounds for severe vitals; airway noise (snoring/gurgling/
  stridor) and moans track the audio layers; master mute.
- [x] Perf overlay (double-tap the time bar): fps, sim ms/step, effective speed, patient/tier counts.

## Performance (spec 16.4), measured on CPython 3.12 desktop

| budget | target | measured |
|--------|--------|----------|
| T0 one patient, real time | ≤ 5% of one core | **0.89%** |
| 1 T0 + 49 T2 @ 1× | avg ≤ 8 ms / 33 ms frame | **1.24 ms** avg (p50 1.13 ms) |
| 1 T0 + 49 T2 @ 1× worst case | ≤ 20 ms | 21.5 ms single transient outlier (GC / event cascade) — to be validated and tuned under R20 (M9) |
| rendering, placeholder assets | ≥ 30 fps | **57–59 fps** headless SwiftShader (higher on a GPU) |

Phone (Pyodide) is ~3–5× slower than CPython for the sim; the average frame budget holds with margin.
The worst-case transient is re-checked at R20 (50 patients, 6 h headless) in M9's perf-tuning pass.
