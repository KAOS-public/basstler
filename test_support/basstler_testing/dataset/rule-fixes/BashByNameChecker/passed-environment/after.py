"""
Runs bash by its name in an environment passed to the call.
"""

from __future__ import annotations

import subprocess
from collections.abc import Mapping
from basstler.bash import Bash


def run(script: str, variables: Mapping[str, str]) -> None:
    """
    Run *script* in the environment *variables*.
    """
    subprocess.run(Bash.locate(environment=variables).command(script), env=variables)
