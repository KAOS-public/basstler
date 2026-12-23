"""
The example project's tests: every module beside this one has to run.
"""

from __future__ import annotations

import runpy
from pathlib import Path

for module in sorted(Path(__file__).parent.glob("*.py")):
    if module.name != Path(__file__).name:
        runpy.run_path(str(module))
