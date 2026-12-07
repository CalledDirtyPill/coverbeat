"""Repository wrapper for the packaged self-test:  python tests/smoke_test.py [--keep]"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from coverbeat.selftest import run  # noqa: E402

if __name__ == '__main__':
    raise SystemExit(0 if run(keep='--keep' in sys.argv)['passed'] else 1)
