# Decisions

One line per decision: decision | reason | spec section.

- splitmix32 is the Weyl step 0x9E3779B9 followed by the murmur3 fmix32 finalizer; reference vectors generated from a C implementation | spec names splitmix32 without a canonical constant set | 4
- RNG floats use 24-bit mantissa (`u32 >> 8` / 2^24) | exactly representable in float32 (Enforce Script parity) | 4
- Sim time is an integer tick count times 10 ms; `World.t` is derived | avoids float drift; determinism | 6.1
- `World.create(seed, config, data)` takes the loaded data tables explicitly; `traumasim.api.new_world` loads them | keeps L1 free of file I/O | 3, 15.2
- Commands with a time earlier than now are applied at the next master step; commands at the same time are applied in submission order | determinism | 3
- Snapshots serialize only body structures that have been touched; untouched structures are rebuilt from data on restore | snapshot size for 50 patients and rewind every 60 s | 16.1, 17.6
- History and snapshot stores are excluded from `state_hash` | they are derived/bookkeeping, not physiological state | 16.1
