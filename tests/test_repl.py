import io
import subprocess
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_repl_starts_and_quits():
    r = subprocess.run([sys.executable, "-m", "traumasim", "repl", "--seed", "3"],
                       input="help\nspawn 2\nlist\nstep 5\nquit\n", capture_output=True,
                       text=True, cwd=ROOT, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "TraumaSim" in r.stdout
    assert "#1" in r.stdout and "#2" in r.stdout


def test_repl_full_playthrough():
    """End to end: injure, assess, treat, give, move, watch, explain, run until, status."""
    script = "\n".join([
        "spawn reference_male",
        "focus 1",
        "injure 1 gsw 9mm at thigh_L",
        "assess 1 pulses",
        "assess 1 gcs",
        "treat 1 iv_access target=arm_L force",
        "step 20",
        "treat 1 tourniquet target=leg_L force",
        "give 1 epinephrine 0.5 iv",
        "move 1 roll",
        "watch 1 2",
        "explain 1 map",
        "run until map > 50",
        "status 1 full",
        "quit",
    ]) + "\n"
    r = subprocess.run([sys.executable, "-m", "traumasim", "repl", "--seed", "7"],
                       input=script, capture_output=True, text=True, cwd=ROOT, timeout=180)
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert "patient 1 spawned" in out
    assert "pulse" in out                 # assess pulses
    assert "GCS" in out                   # assess gcs
    assert "tourniquet" in out            # treat
    assert "SpO2" in out                  # watch monitor line
    assert "frame_version" in out         # status full
    assert "Traceback" not in r.stderr
