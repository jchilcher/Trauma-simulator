"""Signs layer entry point: PresentationFrame = present(patient, world, detail)."""
from __future__ import annotations

FRAME_VERSION = 1


def present(p, w, detail: str) -> dict:
    return {"frame_version": FRAME_VERSION, "patient_id": p.id, "t": w.t, "tier": int(p.tier),
            "status": int(p.status)}
