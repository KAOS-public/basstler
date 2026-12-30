"""
The modules a module of the package imports when it runs in an interpreter of its own.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass

from basstler_testing.script_runner import PythonModuleRunner

# %% running with the imports listed


@dataclass(frozen=True, kw_only=True)
class ImportListingRunner(PythonModuleRunner):
    """
    Runs a module with the interpreter naming each import on standard error.

    ``-X importtime`` leaves out the modules :func:`importlib.import_module` loads, as
    an entry point's are.
    """

    @property
    def command(self) -> tuple[str, ...]:
        """:return: This interpreter, naming its imports and running that module."""
        return (sys.executable, "-v", "-m", self.module_name)


# %% reading the list

NAME_QUOTE = "'"
"""
What the interpreter writes around the name of a module it imported.
"""

IMPORT_LINE_START = f"import {NAME_QUOTE}"
"""
What a line on an import starts with, up to the module's name.
"""


def imported_modules(completed: subprocess.CompletedProcess[str]) -> frozenset[str]:
    """
    :param completed: A run of :class:`ImportListingRunner`.
    :return: The full name of every module it imported.
    """
    return frozenset(
        line.removeprefix(IMPORT_LINE_START).partition(NAME_QUOTE)[0]
        for line in completed.stderr.splitlines()
        if line.startswith(IMPORT_LINE_START)
    )
