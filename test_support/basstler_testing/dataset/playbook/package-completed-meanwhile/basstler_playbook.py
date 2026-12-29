"""
A project's playbook of the steps about the installed package, which lacks a module the
first time it is read, as where another session installs that module meanwhile.
"""

from __future__ import annotations

import os
from pathlib import Path

from basstler.playbook.playbook import Playbook
from basstler.setup.package_steps import (
    AbandonedEnvironmentRemoval,
    InstalledDependencies,
    ReleaseComparison,
)

from basstler_testing.constants.environment import SessionStartStepVariable

INSTALLED_MODULE = Path(os.environ[SessionStartStepVariable.CHECKED_FILE])
"""
Stands in for the module the other session installs.
"""

if not INSTALLED_MODULE.exists():
    INSTALLED_MODULE.touch()
    raise ModuleNotFoundError("No module named 'markdown'")

BASSTLER_PLAYBOOK = Playbook(
    components=(
        AbandonedEnvironmentRemoval(),
        InstalledDependencies(),
        ReleaseComparison(),
    )
)
"""
The playbook the project runs basstler with.
"""
