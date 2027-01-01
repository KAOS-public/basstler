"""
Tests for :mod:`basstler.code_modification.command_line`: what the words given to the
commands change.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from cyclopts import App

from basstler.code_modification.command_line import CodeModificationExitCode
from basstler.code_modification.commands import CodeModificationCommand
from basstler.code_rules.contribution import RulesContribution
from basstler.playbook.command_group import CommandGroup
from basstler.text_file import TextFile

from basstler_testing.constants.paths import CodeModificationSnippet


@pytest.mark.parametrize(
    ("before", "arguments", "after"),
    [
        (
            CodeModificationSnippet.RENAMED_SYMBOL_BEFORE,
            [
                CodeModificationCommand.RENAME,
                *("--old-name", "Serializer", "--new-name", "PythonSerializer"),
            ],
            CodeModificationSnippet.RENAMED_SYMBOL_AFTER,
        ),
        (
            CodeModificationSnippet.RENAMED_SYMBOL_BEFORE,
            [
                CodeModificationCommand.RENAME,
                *("--old-name", "Serializer", "--new-name", "PythonSerializer"),
                "--include-mentions",
            ],
            CodeModificationSnippet.RENAMED_SYMBOL_AND_MENTIONS_AFTER,
        ),
        (
            CodeModificationSnippet.RELOCATED_IMPORT_BEFORE,
            [
                CodeModificationCommand.RELOCATE_IMPORT,
                *("--name", "Mover", "--old-module", "helpers"),
                *("--new-module", "relocated"),
            ],
            CodeModificationSnippet.RELOCATED_IMPORT_AFTER,
        ),
    ],
)
def test_a_command_changes_every_file_named_after_one_paths_option(
    tmp_path: Path, before: Path, arguments: list[str], after: Path
):
    """
    A single ``--paths`` takes several files, as a shell expands a pattern to them.
    """
    files = [TextFile(path=tmp_path / name) for name in ("first.py", "second.py")]
    for file in files:
        file.write(text=TextFile(path=before).read())

    app = App()
    for component in RulesContribution.playbook_components:
        if isinstance(component, CommandGroup):
            app.command(component.app)

    with pytest.raises(SystemExit) as exit_information:
        app(
            [
                CodeModificationCommand.group,
                *arguments,
                "--paths",
                *(file.path.as_posix() for file in files),
            ]
        )

    assert exit_information.value.code == CodeModificationExitCode.CHANGES_MADE
    assert [file.read() for file in files] == [TextFile(path=after).read()] * 2
