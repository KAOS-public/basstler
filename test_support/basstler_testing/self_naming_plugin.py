"""
A plugin whose scripts say which file was started, to test how a command names them.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from basstler.bash import Bash
from basstler.locations import BasstlerVariable, ClaudeCodeVariable, PluginLocation
from basstler_testing.constants.paths import DatasetLocation

# %% the plugin


@dataclass(frozen=True, kw_only=True)
class SelfNamingPlugin:
    """
    A plugin whose every shell script prints the path it was started by.
    """

    root: Path
    """
    The directory holding the plugin.
    """

    @classmethod
    def install_in(cls, *, root: Path) -> SelfNamingPlugin:
        """
        :param root: The directory to create the plugin in.
        :return: The plugin created there.
        """
        (root / PluginLocation.HOOKS).mkdir(parents=True)
        for location in PluginLocation:
            if location.suffix == DatasetLocation.SELF_NAMING_SCRIPT.suffix:
                shutil.copy(DatasetLocation.SELF_NAMING_SCRIPT, root / location)
        return cls(root=root)

    def path_started_by(
        self, *, command: str, root_variable: BasstlerVariable | ClaudeCodeVariable
    ) -> Path:
        """
        :param command: A command starting one of the plugin's scripts.
        :param root_variable: The variable by which *command* names the plugin's root.
        :return: The script bash started.
        """
        # Read from standard input: Git Bash drops quotes of a command line's text.
        result = subprocess.run(
            Bash.locate(environment=os.environ).command(),
            input=command,
            env={**os.environ, root_variable: self.root.as_posix()},
            check=True,
            stdout=subprocess.PIPE,
            encoding="utf-8",
        )
        return Path(result.stdout.removesuffix("\n"))
