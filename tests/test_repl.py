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
