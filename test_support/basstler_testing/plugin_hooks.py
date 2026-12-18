"""
The hooks the plugin under test registers with Claude Code, and the input they are
given, read by a test.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType

from basstler.environment import UserDirectoryVariable
from basstler.locations import (
    BasstlerVariable,
    ClaudeCodeVariable,
    PackageLocation,
    ProjectLocation,
    WorkspaceLocation,
)
from basstler.playbook.hook_event import HookEvent
from basstler.playbook.plugin import HookRegistrationsFile
from basstler.plugin_root import PluginRoot
from basstler.playbook.turn_end import EndingTurn
from basstler.text_file import TextFile

from .constants.environment import SearchPathVariable
from .constants.paths import DatasetLocation, PlaybookSnippet

# %% the registered commands


def registered_hook_commands(event: HookEvent) -> tuple[str, ...]:
    """
    :param event: The event whose hooks are read.
    :return: The command line of every hook the plugin runs on *event*, as registered.
    """
    plugin_root = PluginRoot(Path(os.environ[BasstlerVariable.PLUGIN_ROOT]))
    registrations = HookRegistrationsFile.read_registrations(plugin_root)
    return tuple(
        handler.command
        for group in registrations.hooks[event]
        for handler in group.hooks
    )


# %% the turn a Stop hook is given


def ending_turn(hook_input: DatasetLocation) -> EndingTurn:
    """
    :param hook_input: A dataset ``Stop`` hook input.
    :return: The turn it describes.
    """
    return EndingTurn.from_json(json.loads(TextFile(hook_input).read()))


# %% a hook module run as Claude Code runs it


def project_with_playbook(project_root: Path, snippet: PlaybookSnippet) -> Path:
    """
    :param project_root: An empty directory.
    :param snippet: The project whose playbook module to copy.
    :return: *project_root*, holding *snippet*'s playbook module.
    """
    source = TextFile(snippet / ProjectLocation.PLAYBOOK).read()
    TextFile(project_root / ProjectLocation.PLAYBOOK).write(source)
    return project_root


def run_hook_module(
    module: ModuleType,
    project_root: Path,
    hook_input: str,
    environment: Mapping[str, str] = os.environ,
) -> subprocess.CompletedProcess:
    """
    :param module: The hook's module.
    :param project_root: The project the session works in.
    :param hook_input: What Claude Code writes on the hook's standard input.
    :param environment: The environment the session runs the hook in.
    :return: The module, run as ``python -m`` where a playbook module can import the
        test helpers' steps and the user's cache is in *project_root*, which has
        succeeded.
    """
    test_support = PackageLocation.SOURCE_TREE / WorkspaceLocation.TEST_SUPPORT
    return subprocess.run(
        [sys.executable, "-m", module.__spec__.name],
        input=hook_input,
        capture_output=True,
        encoding="utf-8",
        env={
            **environment,
            ClaudeCodeVariable.PROJECT_DIRECTORY: str(project_root),
            SearchPathVariable.IMPORT_PATH: str(test_support),
            UserDirectoryVariable.CACHE_HOME.variable: str(project_root / ".cache"),
        },
        check=True,
    )
