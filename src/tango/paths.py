import os
from pathlib import Path

# Works from a source checkout or in Docker, where TANGO_ROOT points at the repo files.
ROOT = Path(os.getenv("TANGO_ROOT") or Path(__file__).resolve().parents[2])
