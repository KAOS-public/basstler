"""
Puts the experiment and the harmless-edits experiment it reads its sample from on the
import path.
"""

from __future__ import annotations

import sys
from pathlib import Path

EXPERIMENTS = Path(__file__).resolve().parents[2]
"""
The directory holding all experiments.
"""

for name in ("harmless_edits", "semantic-diff", "semantic-diff/tests"):
    sys.path.insert(0, str(EXPERIMENTS / name))
