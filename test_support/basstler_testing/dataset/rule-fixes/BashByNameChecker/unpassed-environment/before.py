"""
Runs bash by its name with an environment parameter the call does not pass on, so bash
runs in the process's.
"""

from __future__ import annotations

import subprocess
from collections.abc import Mapping


def run(script: str, environment: Mapping[str, str]) -> None:
    """
    Run *script*, whatever *environment* is.
    """
    subprocess.run(
        ["bash", "-c", script],
        check=True,
    )
