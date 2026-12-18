"""AeroTrace FastAPI backend package."""

import sys
from pathlib import Path

# Ensure the repository root is importable so ``ml.*`` packages resolve when
# the API is launched from any working directory.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
