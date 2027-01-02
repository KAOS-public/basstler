"""
The sources the size limits are tested on.
"""

from __future__ import annotations

from basstler.locations import PathEnumeration

from basstler_testing.constants.paths import CodeRulesSettingsSnippet, DatasetLocation


class SizeLimitSnippet(PathEnumeration):
    """
    Python sources at and over the size limits, each named for the limit it passes.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "size-limits"
    """
    The directory holding them.
    """

    LONG_BODIES = DIRECTORY / "long-bodies.py"
    """
    Functions whose bodies are at and over the limit of lines.
    """

    MANY_INPUTS = DIRECTORY / "many-inputs.py"
    """
    Functions, methods and a constructor at and over the limit of inputs.
    """

    MANY_PATHS = DIRECTORY / "many-paths.py"
    """
    Functions at and over the limit of paths.
    """

    COUNTED_PATHS = DIRECTORY / "counted-paths.py"
    """
    Pairs of functions showing what counts as a path and what does not.
    """


class LengthLimitSettings(PathEnumeration):
    """
    ``pyproject.toml`` files stating a project's own limits on length.
    """

    DIRECTORY = CodeRulesSettingsSnippet.DIRECTORY
    """
    The directory holding them.
    """

    LIMITING_LENGTHS = DIRECTORY / "limiting-lengths.toml"
    """
    Limits the length of functions and modules, each below the default.
    """

    NO_FUNCTION_LINES_ALLOWED = DIRECTORY / "no-function-lines-allowed.toml"
    """
    Limits the length of functions to zero lines.
    """

    NO_MODULE_LINES_ALLOWED = DIRECTORY / "no-module-lines-allowed.toml"
    """
    Limits the length of modules to zero lines.
    """

    LIMIT_AS_TEXT = DIRECTORY / "limit-as-text.toml"
    """
    States the number of lines of a function in quotes.
    """

    LIMIT_AS_TRUTH_VALUE = DIRECTORY / "limit-as-truth-value.toml"
    """
    States that there is a limit on modules, not how many lines it is.
    """
