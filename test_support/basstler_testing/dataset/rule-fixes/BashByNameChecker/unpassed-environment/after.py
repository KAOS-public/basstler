"""
Runs bash by its name with an environment parameter the call does not pass on, so bash
runs in the process's.
"""

from __future__ import annotations

import subprocess
from collections.abc import Mapping
import os
from basstler.bash import Bash


def run(code: str, environment: Mapping[str, str]) -> None:
    """
    Run *code*, whatever *environment* is.
    """
    subprocess.run(Bash.locate(environment=os.environ).command("-c", code), check=True)
