"""Test setup: isolated SQLite DB + secret, backend and ml importable, no network needed."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_tmp = tempfile.mkdtemp(prefix="agrisense-test-")
os.environ["AGRISENSE_DB"] = os.path.join(_tmp, "test.db")
os.environ["AGRISENSE_SECRET"] = "test-secret-not-for-production"
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml"))
