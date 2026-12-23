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

    RULE_PLACES_TEMPLATE = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "rule_places.html"
    )
    """
    The page showing every place a learned rule would change.
    """


class CodeRulesProjectLocation(ProjectFile):
    """
    The files the code rules write in a project.
    """

    AGENTS_INSTRUCTIONS = Path("AGENTS.md")
    """
    The instructions agents read, generated from :mod:`basstler.code_rules.rules`.
    """
