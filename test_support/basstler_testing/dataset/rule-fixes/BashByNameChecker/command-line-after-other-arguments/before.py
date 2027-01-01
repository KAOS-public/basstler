"""
Runs bash by its name in a command line that follows the call's other arguments.
"""

from __future__ import annotations

import subprocess
from collections.abc import Mapping


def run(script: str, variables: Mapping[str, str], directory: str) -> None:
    """
    Run *script* in *directory*, first in the environment *variables*.
    """
    subprocess.run(
        cwd=directory,
        env=variables,
        args=["bash", script],
    )
    subprocess.run(
        cwd=directory,
        args=["bash", script],
    )
