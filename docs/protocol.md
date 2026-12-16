# Worker protocol (web app, spec 17.2)

`protocol_version = 1`

This is the message contract between the UI (main thread, `web/js/app.js`) and the simulation
worker (`web/js/worker.js`), which runs the Python engine under Pyodide. It is the same contract
intended for iteration 2 (a WebSocket transport) and the iteration-3 replication subset, so it is
deliberately transport-agnostic: plain JSON objects one way, JSON plus transferable
`Float32Array`s the other.

The version is defined in three places that must move together:

- `traumasim/io/web.py` → `PROTOCOL_VERSION`
- `web/js/config.js` → `PROTOCOL_VERSION`
- this document's header

The worker checks the two code constants against each other at boot and emits an `error` if they
disagree.

## Transport

- One dedicated module `Worker`, created by the UI.
- UI → worker: `worker.postMessage(obj)` — always a plain JSON-serializable object with a `type`.
- Worker → UI: `postMessage(obj, transfer)` — `obj.type` plus payload; waveform buffers are
  transferred (zero-copy) via the structured-clone transfer list.
- The worker owns wall-clock pacing. The UI never advances time directly; it sends `time`
  messages and renders whatever frames/clock arrive.

## UI → worker messages

| `type`       | fields | effect |
|--------------|--------|--------|
| `init`       | `seed:int`, `config:object` | Load Pyodide, unpack `py/traumasim.zip`, construct the Python `Session`, start the loop (initially **paused**). Replies `ready`. |
| `command`    | `cmd:{type,patient_id?,params?}`, `id?` | Submit one spec-15.1 command and apply any now-due commands. Optionally replies `command_result`. |
| `subscribe`  | `patient_id:int`, `detail:"mini"\|"full"\|"inspector"` | Choose the focused patient; the worker then streams `frame` and `waveforms` for it. |
| `time`       | `action:"pause"\|"resume"\|"speed"\|"step"\|"run_until"`, plus `value`, or (`run_until`) `var,op,value,patient_id?,max_s?` | Control pacing. `run_until` steps deterministically until the condition holds or `max_s` sim-seconds pass, then pauses and replies `run_result`. |
| `explain`    | `patient_id:int`, `var:string`, `depth?:int` | Reply `explain_result` with the causal chain. |
| `catalog`    | — | Reply `catalog` with the data-driven menu contents. |
| `snapshot`   | `id?` | Reply `snapshot_result` with a serialized world blob. |
| `restore`    | `blob:string` | Replace the world with the snapshot; replies `restored`. |
| `hash`       | `id?` | Reply `hash_result` with the deterministic state hash. |

## Worker → UI messages

| `type`           | payload | cadence |
|------------------|---------|---------|
| `ready`          | `protocol_version`, `info` | once, after boot |
| `error`          | `where`, `message` | on any failure |
| `clock`          | `clock:{t,speed,paused,effective_speed}` | each loop tick |
| `roster`         | `frames:[mini-frame,…]` | ~`ROSTER_HZ` (2 Hz) |
| `frame`          | `detail`, `frame:PresentationFrame` | up to `LOOP_HZ` (focused patient) |
| `waveforms`      | `patient_id`, `fs`, `kinds:{ecg?,art?,pleth?,capno?:Float32Array}`, `fast?` | each tick while focused and effective speed ≤ `WAVE_MAX_SPEED`; `fast:true` with empty `kinds` above that speed |
| `events`         | `events:[{seq,t,patient_id,kind,severity,text,var,new,chain,refs},…]` | when new events exist |
| `explain_result` | `patient_id`, `result:{var,chain}` | reply to `explain` |
| `run_result`     | `result:{reached,t,var,value}` | reply to `run_until` |
| `catalog`        | `catalog:{templates,drugs,interventions,projectiles,blades,regions,mechanisms,assess_kinds,routes}` | reply to `catalog` |
| `command_result` | `id`, `result:{status,message,data}` | reply to `command` (when `id` given) |
| `snapshot_result`| `id`, `blob` | reply to `snapshot` |
| `restored`       | — | reply to `restore` |
| `hash_result`    | `id`, `hash` | reply to `hash` |

## Frames

Frames are whatever `traumasim.signs.present.present(patient, world, detail)` returns
(`frame_version` 2). `mini` carries `vitals` and `triage`; `full` adds the full presentation
(pose, GCS, pupils, breathing, skin, bleeding, wounds, devices, captions, findings, …);
`inspector` adds an `internal` block of hidden physiology for the Inspector panel. The signs layer
is pure and RNG-free, so requesting a frame never perturbs the deterministic state hash.

## Waveforms

Each channel is synthesized in Python by `traumasim.signs.waveforms` as `n` samples at `fs` Hz,
with phase carried across chunks per (patient, channel) so successive chunks join seamlessly. The
worker turns each Python `float` list into a `Float32Array` and transfers it. The arterial channel
is present only when the patient is pulsatile (tier T0) or carries an arterial-line flag.

## Determinism

The worker contributes only wall-clock pacing and user input; all state lives in Python. Two
sessions given the same seed and the same ordered commands at the same sim-times produce identical
`hash` values regardless of how wall-time was paced, because pacing only chooses the `dt` handed to
`advance()`, and the engine quantizes `dt` to whole master ticks.
