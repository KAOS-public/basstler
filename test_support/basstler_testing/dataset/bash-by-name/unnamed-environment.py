"""
Runs bash by its name in environments the calls build or unpack in place.
"""

from __future__ import annotations

import os
import subprocess

OPTIONS = {"env": {"PATH": "/bin"}}

subprocess.run(["bash", "-c", "true"], env=dict(os.environ))  # violation
subprocess.run(["bash", "-c", "true"], **OPTIONS)  # violation
