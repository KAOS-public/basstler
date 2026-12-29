"""
Breaks one rule in one place, with no other text its check may look for.
"""

from __future__ import annotations

import subprocess

subprocess.run(["git", "log"], text=True)
