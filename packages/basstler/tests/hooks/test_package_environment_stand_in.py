"""
The stand-in for the package's environment that session-start tests run against.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.shell_configuration import ShellConfigurationFunction
from basstler.text_file import TextFile
from basstler_testing import scratch_repository as scratch_repository_module
from basstler_testing.constants.environment import ConfigurationVariable
from basstler_testing.exceptions import IncompleteSuiteEnvironmentError
from basstler_testing.scratch_repository import SCRATCH_IDENTITY, ScratchRepository

# %% refusing an environment a session start would rewrite


def test_refuses_to_stand_in_with_an_interpreter_lacking_the_full_package(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    Refuses to stand in with an interpreter lacking the full package.
    """
    monkeypatch.setattr(
        scratch_repository_module, "distributions", lambda **_: iter(())
    )

    with pytest.raises(IncompleteSuiteEnvironmentError):
        scratch_repository.install_package_environment()


# %% what the stand-in records


@pytest.mark.parametrize(
    ("variable", "printed_by"),
    [
        (
            ConfigurationVariable.INSTALLED_SOURCE_FILE,
            ShellConfigurationFunction.BASSTLER_PACKAGE_SOURCE,
        ),
        (
            ConfigurationVariable.INSTALLED_PLUGIN_DIGEST_FILE,
            ShellConfigurationFunction.PLUGIN_CONTENT_DIGEST,
        ),
    ],
)
def test_the_stand_in_records_what_the_configuration_names_now(
    scratch_repository: ScratchRepository,
    variable: ConfigurationVariable,
    printed_by: ShellConfigurationFunction,
):
    """
    Each file holds what a session start compares it with to find nothing to install.
    """
    scratch_repository.install_package()

    scratch_repository.install_package_environment()

    record = Path(scratch_repository.configuration_value(variable_name=variable))
    assert TextFile(path=record).read() == scratch_repository.configuration_output(
        command=printed_by
    )


def test_the_stand_in_is_the_interpreter_the_configuration_runs(
    scratch_repository: ScratchRepository,
):
    """
    The interpreter it returns is the one every caller then runs the package with.
    """
    scratch_repository.install_package()

    interpreter = scratch_repository.install_package_environment()

    assert interpreter == Path(
        scratch_repository.configuration_value(
            variable_name=ConfigurationVariable.PYTHON
        )
    )


# %% the identity a scratch repository commits as


def test_a_scratch_repository_is_created_with_the_scratch_identity(
    scratch_repository: ScratchRepository,
):
    """
    Git reads the settings written for it.
    """
    assert scratch_repository.local_git_identity() == SCRATCH_IDENTITY
