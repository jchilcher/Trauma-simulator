"""Dev-only: render front and side orthographic projections of all capsules to PNG.

    python tools/anatomy_view.py [out.png] [--kinds bone,vessel,...]
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from traumasim.io.datastore import load_data  # noqa: E402

COLORS = {"bone": "#c8c2a8", "ligament": "#7a7a7a", "vessel": "#c0392b", "nerve": "#e1c22a",
          "spinal_segment": "#e1a800", "organ": "#8e5ea2", "brain_region": "#ff8fb1", "eye": "#3a7bd5",
          "muscle_compartment": "#d98880", "hull": "#dddddd"}


def draw(ax, caps, ui, vi, color, alpha, lw_scale=900):
    for c in caps:
        a = (c.ax, c.ay, c.az)
        b = (c.bx, c.by, c.bz)
        lw = max(0.5, c.r * lw_scale / 2.0)
        ax.plot([a[ui], b[ui]], [a[vi], b[vi]], color=color, alpha=alpha, lw=lw, solid_capstyle="round")


def main():
    out = "anatomy_view.png"
    kinds = None
    for a in sys.argv[1:]:
        if a.startswith("--kinds="):
            kinds = a.split("=", 1)[1].split(",")
        elif not a.startswith("--"):
            out = a
    d = load_data()
    fig, axes = plt.subplots(1, 2, figsize=(12, 14))
    for ax, (ui, title) in zip(axes, ((0, "front (x: patient left -> right of image)"), (2, "side (z anterior ->)"))):
        for h in d.hull:
            draw(ax, h["capsules"], ui, 1, COLORS["hull"], 0.35)
        order = ["muscle_compartment", "organ", "bone", "ligament", "brain_region", "eye", "vessel", "nerve",
                 "spinal_segment"]
        for k in order:
            if kinds and k not in kinds:
                continue
            caps = []
            for sid in d.structure_order:
                sd = d.structure_defs[sid]
                if sd["kind"] == k:
                    caps.extend(sd["capsules"])
            draw(ax, caps, ui, 1, COLORS[k], 0.8 if k in ("vessel", "nerve", "bone") else 0.5)
        ax.set_aspect("equal")
        ax.set_title(title)
        ax.set_ylim(-0.02, 1.8)
        if ui == 0:
            ax.set_xlim(0.45, -0.45)
        else:
            ax.set_xlim(-0.35, 0.4)
        ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(out, dpi=110)
    print("wrote", out)


if __name__ == "__main__":
    main()
