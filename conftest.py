import sys
from pathlib import Path

# make `shared` and `zone_b` importable when running pytest from anywhere
sys.path.insert(0, str(Path(__file__).resolve().parent))
