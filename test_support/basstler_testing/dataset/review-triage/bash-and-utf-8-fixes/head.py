"""
Runs a module with bash sourcing the shell configuration first.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from basstler.bash import Bash

CONFIGURATION = Path("plugin/hooks/configuration.sh")
"""
The shell configuration.
"""


def run() -> None:
    """
    Run bash sourcing the configuration, then handing over to this interpreter.
    """
    subprocess.run(
        Bash.locate(environment=os.environ).command(
            "-c",
            'source "$0" && exec "$@"',
            CONFIGURATION.as_posix(),
            sys.executable,
        ),
        check=True,
    )


def configuration_text() -> str:
    """
    :return: The configuration's text.
    """
    return CONFIGURATION.read_text(encoding="utf-8")
