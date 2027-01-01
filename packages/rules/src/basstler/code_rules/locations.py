"""
The files and directories the code rules name.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from basstler.locations import (
    INSTALLED_PACKAGE,
    InstructionsTemplateFile,
    PackageFile,
    ProjectFile,
    ProjectLocation,
    ShippedPath,
)
from basstler.suite_reads import ProbedName


class CodeRulesInstructionsTemplate(InstructionsTemplateFile):
    """
    The template ``AGENTS.md`` is rendered from.
    """

    AGENTS = INSTALLED_PACKAGE.shipped(path=ShippedPath.TEMPLATES / "agents.md.jinja")
    """
    The content of ``AGENTS.md``: rules under the headings of their sections.
    """


class CodeRulesPackageLocation(PackageFile):
    """
    The files of the installed package the code rules read.
    """

    GITHUB_REPOSITORY_MODULE = INSTALLED_PACKAGE.shipped(
        path=Path("github") / "repository.py"
    )
    """
    The module whose :class:`basstler.github.repository.Repository` builds every
    address within a repository.
    """


class CodeRulesProjectLocation(ProjectFile):
    """
    The files the code rules write in a project.
    """

    AGENTS_INSTRUCTIONS = ProjectLocation.AGENTS_INSTRUCTIONS.value
    """
    The instructions agents read, generated from :mod:`basstler.code_rules.rules`.
    """


# %% the files that configure checks and instruct agents


class PytestSettingsFile(StrEnum):
    """
    The files that change how tests are collected and run.
    """

    CONFTEST = ProbedName.PYTEST_PLUGINS.value
    PYTEST_INI = ProbedName.PYTEST_INI.value
    HIDDEN_PYTEST_INI = ProbedName.HIDDEN_PYTEST_INI.value
    PYTEST_TOML = ProbedName.PYTEST_TOML.value
    HIDDEN_PYTEST_TOML = ProbedName.HIDDEN_PYTEST_TOML.value
    TOX_INI = ProbedName.TOX_INI.value
    SETUP_CFG = ProbedName.SETUP_CFG.value


class LinterSettingsFile(StrEnum):
    """
    The files that configure a linter or a formatter.
    """

    RUFF = "ruff.toml"
    HIDDEN_RUFF = ".ruff.toml"
    PRE_COMMIT = ".pre-commit-config.yaml"
    EDITOR_CONFIGURATION = ".editorconfig"
    FLAKE8 = ".flake8"
    MYPY = "mypy.ini"
    PYLINT = ".pylintrc"


class AgentInstructionsFile(StrEnum):
    """
    The files stating rules to agents, in any directory.
    """

    AGENTS = ProjectLocation.AGENTS_INSTRUCTIONS.name
    CLAUDE = "CLAUDE.md"
    LOCAL_CLAUDE = ProjectLocation.LOCAL_INSTRUCTIONS.name
