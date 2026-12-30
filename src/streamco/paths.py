import os
from pathlib import Path

# Works from a source checkout or in Docker, where STREAMCO_ROOT points at the repo files.
ROOT = Path(os.getenv("STREAMCO_ROOT") or Path(__file__).resolve().parents[2])
