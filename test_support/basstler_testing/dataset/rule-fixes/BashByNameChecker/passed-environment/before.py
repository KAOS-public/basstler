"""
Runs bash by its name in an environment passed to the call.
"""

from __future__ import annotations

import subprocess
from collections.abc import Mapping


def run(script: str, variables: Mapping[str, str]) -> None:
    """
    Run *script* in the environment *variables*.
    """
    subprocess.run(["bash", script], env=variables)
