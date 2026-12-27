"""
Tests for the line the shell configuration shows for a failed install.
"""

from __future__ import annotations

import pytest

from basstler.shell_configuration import ShellConfigurationFunction
from basstler.text_file import TextFile
from basstler_testing.constants.paths import RecordedInstallerOutput
from basstler_testing.scratch_repository import ScratchRepository

# %% what is shown of each kind of output


@pytest.mark.parametrize(
    "case",
    [
        case
        for case in RecordedInstallerOutput
        if case is not RecordedInstallerOutput.DIRECTORY
    ],
    ids=lambda case: case.value.name,
)
def test_the_line_keeps_the_error_and_its_innermost_cause(
    scratch_repository: ScratchRepository, case: RecordedInstallerOutput
):
    """
    Each case is what one kind of failure printed.
    """
    printed = case.value / "printed.txt"

    shown = scratch_repository.configuration_output(
        command=f'{ShellConfigurationFunction.INSTALLER_ERROR} "$(cat "{printed.as_posix()}")"'
        f" | {ShellConfigurationFunction.TEXT_WITHOUT_CREDENTIALS}"
    )

    assert shown.rstrip("\n") == TextFile(path=case.value / "line.txt").read().rstrip()
