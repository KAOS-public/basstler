"""
The fixtures the setup's tests share.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.locations import BasstlerVariable
from basstler.setup.basstler_home import BasstlerHome
from basstler.setup.environment import SetupBasstlerVariable
from basstler.setup.package_environment import PackageEnvironment
from basstler.text_file import TextFile

# %% another project's environment


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """
    :return: The directory of another project than the session's.
    """
    directory = tmp_path / "other-project"
    directory.mkdir()
    return directory


@pytest.fixture
def environment(
    project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> PackageEnvironment:
    """
    :return: The package environment of :func:`project`, while the session runs its own.
    """
    monkeypatch.setenv(SetupBasstlerVariable.HOME, str(tmp_path / "home"))
    monkeypatch.delenv(BasstlerVariable.ENVIRONMENT_DIRECTORY, raising=False)
    home = BasstlerHome.from_current_user()
    environment = PackageEnvironment(
        home=home, directory=home.environments / "other-project-1"
    )
    environment.directory.mkdir(parents=True)
    TextFile(path=environment.project_record).write(text=f"{project.as_posix()}\n")
    return environment
