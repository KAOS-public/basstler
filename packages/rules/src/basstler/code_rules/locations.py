"""
The files and directories the code rules name.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import (
    INSTALLED_PACKAGE,
    InstructionsTemplateFile,
    PackageFile,
    ProjectFile,
    ShippedPath,
)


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

    ABBREVIATIONS = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "abbreviations.json"
    )
    """
    The abbreviations no name may use, each with the word it stands for.
    """


class CodeRulesProjectLocation(ProjectFile):
    """
    The files of a project the code rules write or read.
    """

    AGENTS_INSTRUCTIONS = Path("AGENTS.md")
    """
    The instructions agents read, generated from :mod:`basstler.code_rules.rules`.
    """

    ABBREVIATIONS = Path("basstler_abbreviations.json")
    """
    A project's own changes to the abbreviations no name may use.
    """
