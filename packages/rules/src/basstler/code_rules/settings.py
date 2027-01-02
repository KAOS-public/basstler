"""
What a project's ``pyproject.toml`` states for the check of its code.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated

from pydantic import Field

from basstler.code_rules.source_project import SourceProject
from basstler.json_model import ValidatedJSONModel
from basstler.locations import WorkspaceLocation

# %% the settings

type LineLimit = Annotated[int, Field(strict=True, gt=0)]
"""
How many lines code may have, which a text or a truth value does not state.
"""


class CodeRulesSettings(ValidatedJSONModel):
    """
    The ``[tool.basstler.code-rules]`` table of a project's ``pyproject.toml``.
    """

    excluded_paths: tuple[re.Pattern[str], ...] = Field(default=(), alias="exclude")
    """
    The patterns found in the paths of the files left unchecked, each path relative to
    the project's root and written with forward slashes.
    """

    disabled_rule_names: tuple[str, ...] = Field(default=(), alias="disabled-rules")
    """
    The rules the project does not follow, each after its section, such as
    ``DocumentationRules.SHORT_DOCSTRINGS``.
    """

    function_length_limit: LineLimit = Field(default=20, alias="function-length-limit")
    """
    The most lines of code the body of a function may have.
    """

    module_length_limit: LineLimit = Field(default=500, alias="module-length-limit")
    """
    The most lines a module may have.
    """

    @classmethod
    def from_project(cls, *, project_root: Path) -> CodeRulesSettings:
        """
        :param project_root: A project's root directory.
        :return: Its settings, empty where it has no ``pyproject.toml`` or no such
            table.
        :raises pydantic.ValidationError: If a setting is not of its type: a list of
            texts, a regular expression for each excluded path, a positive number.
        """
        if not (project_root / WorkspaceLocation.METADATA).is_file():
            return cls()
        return ProjectMetadata.from_json(
            data=SourceProject(directory=project_root).tables
        ).tool.basstler.code_rules

    def excludes(self, *, path: Path, project_root: Path) -> bool:
        """
        :param path: A file.
        :param project_root: The root of the project these are the settings of.
        :return: Whether the project leaves the file unchecked; never for a file outside
            it.
        """
        file = path.resolve()
        root = project_root.resolve()
        if not file.is_relative_to(root):
            return False
        relative_path = file.relative_to(root).as_posix()
        return any(pattern.search(relative_path) for pattern in self.excluded_paths)


# %% where they are stated


class BasstlerTools(ValidatedJSONModel):
    """
    The ``[tool.basstler]`` table of a ``pyproject.toml``.
    """

    code_rules: CodeRulesSettings = Field(
        default_factory=CodeRulesSettings, alias="code-rules"
    )
    """
    The settings of the check.
    """


class ProjectTools(ValidatedJSONModel):
    """
    The ``[tool]`` table of a ``pyproject.toml``.
    """

    basstler: BasstlerTools = Field(default_factory=BasstlerTools)
    """
    What the project states for basstler's own tools.
    """


class ProjectMetadata(ValidatedJSONModel):
    """
    The part of a ``pyproject.toml`` the check reads.
    """

    tool: ProjectTools = Field(default_factory=ProjectTools)
    """
    Its ``[tool]`` table.
    """
