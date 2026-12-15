import subprocess, sys
from pathlib import Path
def test_demo_eval_gate():
    root = Path(__file__).resolve().parents[2]
    out = subprocess.run([sys.executable, str(root/"eval/ci_eval.py")],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "FAIL" not in out.stdout
